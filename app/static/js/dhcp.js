'use strict';
const $ = id => document.getElementById(id);
let ESTADO = null;
let editando = null;

document.querySelectorAll('.tab-btn').forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll('.tab-section').forEach(s => s.classList.add('d-none'));
  $(b.dataset.alvo).classList.remove('d-none');
  document.querySelectorAll('.tab-btn').forEach(x => x.setAttribute('aria-selected', 'false'));
  b.setAttribute('aria-selected', 'true');
  if (b.dataset.alvo === 'h-logs') carregarLogs(1);
}));

const fmtSeg = s => s >= 60 ? `${Math.floor(s / 60)} min ${s % 60} s` : `${s} s`;

function render() {
  const e = ESTADO, s = e.servidor || {}, c = e.coleta, desat = c.desatualizado;
  $('cartoesDhcp').classList.toggle('desatualizado', desat);
  $('coletaInfo').textContent = `Fonte: ${c.fonte || '-'} • coleta ${idade(c.idade_s)}${desat ? ' • DESATUALIZADO: estado desconhecido (não significa serviço parado)' : ''}${c.erro ? ' • erro: ' + c.erro : ''}`;
  const est = desat ? 'desconhecido' : ({ active: 'ativo', inactive: 'inativo', failed: 'falha' }[s.kea] || 'desconhecido');
  $('keaEstado').innerHTML = `<span class="estado estado-${est}">${est}</span>`;
  $('interfaces').textContent = desat ? 'desconhecido' : ((s.interfaces || []).join(', ') || 'nenhuma');
  $('socket67').textContent = (s.socket67 || []).length ? `UDP 67: ${s.socket67.join(' ')}` : 'sem socket na porta 67';
  $('validacao').textContent = desat ? 'desconhecido' : (s.validacao_ok ? 'válida' : 'com erro');
  const ativas = (s.concessoes || []).filter(x => x.ativa);
  $('qtdConc').textContent = desat ? '?' : String(ativas.length);
  const atual = e.versoes.find(v => v.atual);
  $('versaoAtual').textContent = atual ? `configuração v${atual.numero} em vigor` : 'DHCP ainda não ativado pelo console';
  if ($('blocoAtivar')) $('blocoAtivar').classList.toggle('d-none', e.aplicada);
  if (e.tarefa_aberta) aviso('avisoGeral', 'pendente', `Tarefa #${e.tarefa_aberta.id} (${e.tarefa_aberta.tipo}) ${NOMES_SITUACAO[e.tarefa_aberta.situacao]}.`);
  else if ($('avisoGeral').textContent.includes('Tarefa #')) $('avisoGeral').innerHTML = '';

  $('tbConc').innerHTML = (s.concessoes || []).length ? s.concessoes.map(x =>
    `<tr><td class="fw-semibold">${esc(x.ip)}</td><td><code>${esc(x.mac)}</code></td><td>${esc(x.hostname)}</td>
     <td>${x.ativa ? '<span class="estado estado-ativo">ativa</span>' : `<span class="estado estado-inativo">${esc(x.estado === 'concedida' ? 'expirada' : x.estado)}</span>`}</td>
     <td>${x.ativa ? fmtSeg(x.restante_s) : '—'} <span class="fonte">de ${x.validade_s} s</span></td>
     <td class="small">${new Date(x.expira * 1000).toLocaleString()}</td>
     <td>${x.reserva ? (x.confere_reserva ? 'sim (reservado)' : `<span class="estado estado-desconhecido">reserva é ${esc(x.reserva)}: vale na renovação</span>`) : 'sem reserva'}</td></tr>`).join('')
    : '<tr><td colspan="7" class="text-muted">Nenhuma concessão registrada.</td></tr>';

  const podeCfg = !!$('formRes');
  $('tbRes').innerHTML = e.reservas.length ? e.reservas.map(r =>
    `<tr><td><code>${esc(r.mac)}</code></td><td class="fw-semibold">${esc(r.ip)}</td><td>${esc(r.hostname)}</td><td>${esc(r.descricao)}</td>
     <td>${podeCfg ? `<button class="btn btn-outline-primary btn-sm" data-edit="${esc(r.mac)}">Editar</button>
        <button class="btn btn-outline-danger btn-sm" data-del="${esc(r.mac)}">Remover</button>` : ''}</td></tr>`).join('')
    : '<tr><td colspan="5" class="text-muted">Nenhuma reserva.</td></tr>';
  document.querySelectorAll('[data-edit]').forEach(b => b.addEventListener('click', () => editar(b.dataset.edit)));
  document.querySelectorAll('[data-del]').forEach(b => b.addEventListener('click', () => remover(b.dataset.del)));

  $('tbVer').innerHTML = e.versoes.length ? e.versoes.map(v =>
    `<tr><td>${v.numero}${v.atual ? ' <span class="badge bg-success">em vigor</span>' : ''}</td><td>${esc(v.situacao)}</td><td>${esc(v.origem)}</td>
     <td>${esc(v.usuario)}</td><td>${esc(v.criada)}</td><td class="small">${esc(v.motivo || '')}</td>
     <td><button class="btn btn-outline-secondary btn-sm" data-vver="${v.numero}">Ver</button>
     ${podeCfg && !v.atual && v.situacao === 'aplicada' ? `<button class="btn btn-outline-warning btn-sm" data-vrest="${v.numero}">Restaurar</button>` : ''}</td></tr>`).join('')
    : '<tr><td colspan="7" class="text-muted">Nenhuma versão.</td></tr>';
  document.querySelectorAll('[data-vver]').forEach(b => b.addEventListener('click', () => verVersao(b.dataset.vver)));
  document.querySelectorAll('[data-vrest]').forEach(b => b.addEventListener('click', () => restaurar(b.dataset.vrest)));
}

let falhas = 0;
async function atualizar() {
  const r = await api('/api/dhcp/estado', { polling: true });
  if (!r.ok) { if (++falhas >= 3) aviso('avisoGeral', 'indisponivel', `${falhas} ciclos sem resposta; dados desatualizados.`); return; }
  falhas = 0; ESTADO = r.corpo; render();
}
setInterval(atualizar, 5000);
atualizar();

async function enviar(url, dados, alvo) {
  const r = await api(url, { metodo: 'POST', dados: { ...dados, chave: novaChave() } });
  if (!r.ok) { avisoResposta(alvo, r); return null; }
  return acompanharTarefa(r.corpo.tarefa, alvo, () => atualizar());
}

$('btnAtivar')?.addEventListener('click', () => {
  if (!$('chkSegmento').checked) { aviso('servicoResult', 'falha', 'Marque a confirmação de que não há outro DHCP no segmento.'); return; }
  if (!confirmarAcao('Kea DHCPv4', 'ATIVAR na enp0s8 (rede interna)', 'o servidor passa a responder pedidos DHCP na rede do laboratório (faixa .100–.150).')) return;
  enviar('/api/dhcp/ativar', { sem_outro_dhcp: true }, 'servicoResult');
});

document.querySelectorAll('[data-servico]').forEach(b => b.addEventListener('click', () => {
  const acao = b.dataset.servico;
  const d = { start: ['INICIAR', 'o servidor volta a conceder e renovar endereços.'],
    restart: ['REINICIAR', 'pedidos feitos durante o reinício ficam sem resposta; concessões existentes continuam válidas.'],
    stop: ['PARAR', 'clientes não conseguem obter nem renovar endereços; quem já tem concessão a mantém até expirar.'] }[acao];
  if (!confirmarAcao('Kea DHCPv4', d[0], d[1])) return;
  enviar('/api/dhcp/servico', { acao, servidor: 'debian' }, 'servicoResult');
}));

function limpar() { editando = null; $('formRes').reset(); $('rMac').readOnly = false; $('tituloRes').textContent = 'Criar reserva'; $('rCancelar').classList.add('d-none'); }
function editar(mac) {
  const r = ESTADO.reservas.find(x => x.mac === mac);
  editando = mac; $('rMac').value = r.mac; $('rMac').readOnly = true; $('rIp').value = r.ip; $('rHost').value = r.hostname; $('rDesc').value = r.descricao;
  $('tituloRes').textContent = `Alterar reserva de ${mac}`; $('rCancelar').classList.remove('d-none'); $('rIp').focus();
}
$('rCancelar')?.addEventListener('click', limpar);
$('formRes')?.addEventListener('submit', async ev => {
  ev.preventDefault();
  const dados = { mac: $('rMac').value.trim(), ip: $('rIp').value.trim(), hostname: $('rHost').value.trim(), descricao: $('rDesc').value.trim() };
  if (editando) dados.substituir = editando;
  if (!confirmarAcao('Kea DHCPv4', `${editando ? 'alterar' : 'criar'} reserva ${dados.mac} → ${dados.ip}`,
    'nova versão da configuração, validada com kea-dhcp4 -t; o Kea reinicia. Concessões ativas não são revogadas.')) return;
  const t = await enviar('/api/dhcp/reservas', dados, 'resResult');
  if (t && t.situacao === 'concluida') limpar();
});
function remover(mac) {
  if (!confirmarAcao('Kea DHCPv4', `remover reserva de ${mac}`, 'a concessão ativa desse cliente NÃO é revogada; na próxima solicitação ele pode receber um IP da faixa dinâmica.')) return;
  enviar(`/api/dhcp/reservas/${encodeURIComponent(mac)}/remover`, {}, 'resResult');
}

async function verVersao(n) {
  const r = await api(`/api/dhcp/versoes/${n}`);
  if (!r.ok) return avisoResposta('verResult', r);
  $('verConteudo').classList.remove('d-none');
  $('verConteudo').textContent = `// versão ${r.corpo.numero} • ${r.corpo.situacao} • sha256 ${r.corpo.sha256}\n${r.corpo.conteudo}`;
}
function restaurar(n) {
  if (!confirmarAcao('Kea DHCPv4', `restaurar a versão ${n}`, 'é criada uma NOVA versão com as reservas da versão escolhida.')) return;
  enviar(`/api/dhcp/versoes/${n}/restaurar`, {}, 'verResult');
}

async function carregarLogs(pagina) {
  const r = await api(`/api/dhcp/logs?q=${encodeURIComponent($('lQ').value)}&pagina=${pagina}`);
  if (!r.ok) return avisoResposta('logsBox', r);
  $('logsInfo').textContent = `${r.corpo.total} linha(s) • coleta ${idade(r.corpo.idade_s)}${r.corpo.desatualizado ? ' • DESATUALIZADO' : ''}`;
  $('logsBox').textContent = r.corpo.linhas.length ? r.corpo.linhas.join('\n') : 'Nenhuma linha.';
  paginador($('logsPag'), r.corpo.pagina, r.corpo.paginas, carregarLogs);
}
$('formLogs').addEventListener('submit', ev => { ev.preventDefault(); carregarLogs(1); });
