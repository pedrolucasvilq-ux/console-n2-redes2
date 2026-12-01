'use strict';

// ---------------------------------------------------------------- abas
document.querySelectorAll('.tab-btn').forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll('.tab-section').forEach(s => s.classList.add('d-none'));
  document.getElementById(b.dataset.alvo).classList.remove('d-none');
  document.querySelectorAll('.tab-btn').forEach(x => x.setAttribute('aria-selected', 'false'));
  b.setAttribute('aria-selected', 'true');
  if (b.dataset.alvo === 'sec-logs') carregarLogs(1);
}));

// ---------------------------------------------------------------- graficos
const chartCpu = new Chart(document.getElementById('chartCpuMem'), {
  type: 'line',
  data: { labels: [], datasets: [
    { label: 'CPU (%)', data: [], borderColor: '#0d6efd', tension: 0.3 },
    { label: 'Memória usada (GiB)', data: [], borderColor: '#198754', borderDash: [6, 3], tension: 0.3 }] },
  options: { animation: false, scales: { y: { beginAtZero: true } } },
});
const chartHttp = new Chart(document.getElementById('chartHttp'), {
  type: 'line',
  data: { labels: [], datasets: [{ label: 'Conexão TCP ao Apache (ms)', data: [], borderColor: '#b58100', tension: 0.3 }] },
  options: { animation: false, scales: { y: { beginAtZero: true } } },
});

// ---------------------------------------------------------------- polling (4 s; desatualizado apos 3 ciclos sem resposta)
const INTERVALO = 4000;
let falhas = 0;

function marcarDesatualizado(texto) {
  const st = document.getElementById('status-coleta');
  st.className = 'badge bg-warning text-dark';
  st.textContent = texto;
  document.getElementById('cartoes').classList.add('desatualizado');
}

function fmtUptime(s) {
  const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
  return `${d}d ${h}h ${m}min`;
}

async function atualizar() {
  const r = await api('/api/metrics', { polling: true });
  if (!r.ok) {
    falhas++;
    if (falhas >= 3) marcarDesatualizado(`DESATUALIZADO: ${falhas} ciclos sem resposta. Estado dos serviços: desconhecido.`);
    else document.getElementById('status-coleta').textContent = `Sem resposta (${falhas}/3)…`;
    return;
  }
  falhas = 0;
  const m = r.corpo.metricas;
  const st = document.getElementById('status-coleta');
  st.className = 'badge bg-success';
  st.textContent = `Atualizado: ${new Date(m.coletado_em).toLocaleTimeString()} (a cada 4 s)`;
  document.getElementById('cartoes').classList.remove('desatualizado');
  document.getElementById('cpu-val').textContent = `${m.cpu.valor} ${m.cpu.unidade}`;
  document.getElementById('cpu-fonte').textContent = m.cpu.fonte;
  document.getElementById('mem-val').textContent = `${m.memoria.usado} / ${m.memoria.total} ${m.memoria.unidade}`;
  document.getElementById('mem-fonte').textContent = m.memoria.fonte;
  document.getElementById('disk-val').textContent = `${m.disco.usado} / ${m.disco.total} ${m.disco.unidade}`;
  document.getElementById('disk-fonte').textContent = m.disco.fonte;
  document.getElementById('uptime-val').textContent = fmtUptime(m.uptime.valor);
  document.getElementById('uptime-fonte').textContent = m.uptime.fonte;
  document.getElementById('lat-fonte').textContent = `${m.latencia.fonte}: ${m.latencia.valor ?? 'sem conexão'} ${m.latencia.valor !== null ? m.latencia.unidade : ''}`;

  const hora = new Date(m.coletado_em).toLocaleTimeString();
  [chartCpu, chartHttp].forEach(c => { if (c.data.labels.length > 20) { c.data.labels.shift(); c.data.datasets.forEach(d => d.data.shift()); } });
  chartCpu.data.labels.push(hora); chartCpu.data.datasets[0].data.push(m.cpu.valor); chartCpu.data.datasets[1].data.push(m.memoria.usado); chartCpu.update();
  chartHttp.data.labels.push(hora); chartHttp.data.datasets[0].data.push(m.latencia.valor); chartHttp.update();

  const sc = r.corpo.servicos_coleta;
  document.getElementById('servicos-fonte').textContent =
    `Fonte: ${sc.fonte || '-'} • coleta ${idade(sc.idade_s)}${sc.desatualizado ? ' • DESATUALIZADO (worker sem resposta): estado desconhecido' : ''}`;
  document.getElementById('card-servicos').classList.toggle('desatualizado', !!sc.desatualizado);
  const tb = document.getElementById('services-tbody');
  if (!r.corpo.servicos.length) { tb.innerHTML = '<tr><td colspan="4">Sem dados de coleta (o worker está ligado?).</td></tr>'; return; }
  tb.innerHTML = r.corpo.servicos.map(s =>
    `<tr><td class="fw-semibold">${esc(s.nome)}</td><td><code>${esc(s.unidade)}</code></td><td><code>${esc(s.porta)}</code></td>
     <td><span class="estado estado-${esc(s.estado)}">${esc(s.estado)}</span></td></tr>`).join('');
}
setInterval(atualizar, INTERVALO);
atualizar();

// ---------------------------------------------------------------- FTP
document.getElementById('ftpForm').addEventListener('submit', async e => {
  e.preventDefault();
  const arq = document.getElementById('ftpFile').files[0];
  if (!arq) return;
  const fd = new FormData(); fd.append('file', arq);
  aviso('ftpResult', 'pendente', 'Enviando por FTP e conferindo…');
  const r = await api('/api/ftp/upload', { metodo: 'POST', form: fd });
  if (!r.ok) return avisoResposta('ftpResult', r);
  const b = r.corpo;
  const ok = b.integro_ftp && b.integro_site;
  document.getElementById('ftpResult').innerHTML =
    `<div class="alert alert-${ok ? 'success' : 'warning'}"><strong>${ok ? 'Íntegro' : 'Divergência'}:</strong> ${esc(b.arquivo)} (${b.tamanho_bytes} bytes)<br>
     Listagem FTP: ${esc(b.etapas.listagem)} • HTTP: ${esc(b.etapas.http)}<br>
     SHA-256 original: <code>${esc(b.hash_original)}</code><br>
     SHA-256 baixado por FTP: <code>${esc(b.hash_ftp)}</code> ${b.integro_ftp ? '(confere)' : '(NÃO confere)'}<br>
     SHA-256 pelo site: <code>${esc(b.hash_http ?? 'indisponível')}</code> ${b.integro_site ? '(confere)' : '(NÃO confere)'}<br>
     <a href="${esc(b.url_site)}" target="_blank" rel="noopener">Abrir no site</a></div>`;
});

// ---------------------------------------------------------------- e-mail
document.getElementById('emailForm').addEventListener('submit', async e => {
  e.preventDefault();
  aviso('emailResult', 'pendente', 'Enviando…');
  const r = await api('/api/email/send', { metodo: 'POST', dados: {
    sender: document.getElementById('emailSender').value, password: document.getElementById('emailPass').value,
    recipient: document.getElementById('emailRecipient').value, subject: document.getElementById('emailSubject').value,
    body: document.getElementById('emailBody').value } });
  document.getElementById('emailPass').value = '';
  if (!r.ok) return avisoResposta('emailResult', r);
  const b = r.corpo;
  document.getElementById('emailResult').innerHTML =
    `<div class="alert alert-${b.smtp_aceito && b.imap_enviados ? 'success' : 'warning'}">
     Identificador no assunto: <code>[console ${esc(b.identificador)}]</code><br>
     SMTP (aceitação pelo Postfix): <strong>${b.smtp_aceito ? 'aceito' : 'não aceito'}</strong> ${esc(b.erro_smtp || '')}<br>
     IMAP (cópia em ${esc(b.pasta_enviados || 'Enviados')}): <strong>${b.imap_enviados ? 'gravada' : 'não gravada'}</strong> ${esc(b.erro_imap || '')}</div>`;
});

// ---------------------------------------------------------------- hostname (tarefa)
document.getElementById('sshForm').addEventListener('submit', async e => {
  e.preventDefault();
  const nome = document.getElementById('newHostname').value.trim();
  if (!confirmarAcao('sistema (hostnamectl)', `alterar hostname para "${nome}"`, 'o nome do servidor muda imediatamente; prompts e logs passam a usar o novo nome.')) return;
  const r = await api('/api/ssh/hostname', { metodo: 'POST', dados: { hostname: nome, chave: novaChave() } });
  if (!r.ok) return avisoResposta('sshResult', r);
  acompanharTarefa(r.corpo.tarefa, 'sshResult');
});

// ---------------------------------------------------------------- logs
async function carregarLogs(pagina) {
  const q = encodeURIComponent(document.getElementById('logsQ').value);
  const u = encodeURIComponent(document.getElementById('logsUnidade').value);
  const r = await api(`/api/logs?q=${q}&unidade=${u}&pagina=${pagina}`);
  const box = document.getElementById('logsTerminal');
  if (!r.ok) { avisoResposta(box, r); return; }
  document.getElementById('logsInfo').textContent =
    `${r.corpo.total} linha(s) • fonte: ${r.corpo.coleta.fonte || '-'} • coleta ${idade(r.corpo.coleta.idade_s)}${r.corpo.coleta.desatualizado ? ' • DESATUALIZADO' : ''}`;
  box.textContent = r.corpo.linhas.length ? r.corpo.linhas.join('\n') : 'Nenhuma linha para este filtro.';
  paginador(document.getElementById('logsPag'), r.corpo.pagina, r.corpo.paginas, carregarLogs);
}
document.getElementById('logsForm').addEventListener('submit', e => { e.preventDefault(); carregarLogs(1); });
