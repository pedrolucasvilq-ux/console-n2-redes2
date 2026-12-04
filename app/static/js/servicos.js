'use strict';
const $ = id => document.getElementById(id);
const NOMES = { apache2: 'Apache (HTTP)', vsftpd: 'vsftpd (FTP)', postfix: 'Postfix (SMTP)', dovecot: 'Dovecot (IMAP)', ssh: 'OpenSSH (SSH)' };
const PODE_OPERAR = !!document.querySelector('[data-ssh]');
const CONSEQ = {
  apache2: 'o site e o download dos arquivos publicados ficam fora do ar.',
  vsftpd: 'envios e downloads por FTP falham até o serviço voltar.',
  postfix: 'novas mensagens não são aceitas; as que estão na fila esperam.',
  dovecot: 'clientes IMAP não acessam as caixas; mensagens continuam chegando.',
  ssh: 'conexões SSH novas são recusadas. O console religa o SSH pelo executor local, sem depender de SSH.',
};
let ESTADO = null;

function render() {
  const e = ESTADO, d = e.dados || {}, c = e.coleta;
  $('cardServicos').classList.toggle('desatualizado', c.desatualizado);
  $('coletaInfo').textContent = `Fonte: ${c.fonte || '-'} • coleta ${idade(c.idade_s)}${c.desatualizado ? ' • DESATUALIZADO: estado desconhecido' : ''}${c.erro ? ' • erro: ' + c.erro : ''}`;
  const abertas = new Set(e.tarefas_abertas.map(t => t.recurso));
  $('tbServicos').innerHTML = Object.entries(d.servicos || {}).map(([u, s]) => {
    const est = { active: 'ativo', inactive: 'inativo', failed: 'falha' }[s.estado] || 'desconhecido';
    const ocupado = abertas.has(`base-${u}`);
    const botoes = PODE_OPERAR && !ocupado ? ['start', 'restart', 'stop'].map(a =>
      `<button class="btn btn-sm btn-${{ start: 'success', restart: 'warning', stop: 'danger' }[a]}" data-u="${u}" data-a="${a}">${{ start: 'Iniciar', restart: 'Reiniciar', stop: 'Parar' }[a]}</button>`).join(' ') : (ocupado ? '<span class="fonte">tarefa em andamento…</span>' : '');
    return `<tr><td class="fw-semibold">${esc(NOMES[u])}</td><td><code>${esc(u)}</code></td><td><span class="estado estado-${est}">${est}</span></td>
      <td>${s.porta} ${s.escutando ? '(escutando)' : '(fechada)'}</td><td>${esc(s.habilitado)}</td><td>${botoes}</td></tr>`;
  }).join('') || '<tr><td colspan="6">Sem coleta ainda.</td></tr>';
  document.querySelectorAll('[data-u]').forEach(b => b.addEventListener('click', () => servico(b.dataset.u, b.dataset.a)));
  const cf = d.configs || {};
  const un = { vsftpd: cf.vsftpd === 0 ? 'sem limite (0)' : cf.vsftpd, postfix: cf.postfix != null ? cf.postfix + ' MiB' : null, dovecot: cf.dovecot, ssh: cf.ssh };
  Object.entries(un).forEach(([s, v]) => { const el = $(`cfg-${s}`); if (el) el.textContent = v ?? 'desconhecido'; });
  $('sshIdentidade').textContent = (d.ssh_identidade_host || []).join(' | ') || 'não disponível';
  $('vhosts').textContent = (d.apache_vhosts || []).join(' • ');
  const f = d.fila_postfix || {};
  $('fila').innerHTML = f.erro ? `<span class="text-danger">${esc(f.erro)}</span>` :
    `<p class="mb-1"><strong>${f.total ?? 0}</strong> mensagem(ns) na fila ${Object.entries(f.por_fila || {}).map(([k, v]) => `• ${esc(k)}: ${v}`).join(' ')}</p>` +
    ((f.mensagens || []).length ? `<table class="table table-sm"><thead><tr><th>ID</th><th>Fila</th><th>De</th><th>Para</th><th>Motivo</th></tr></thead><tbody>${f.mensagens.map(m =>
      `<tr><td><code>${esc(m.id)}</code></td><td>${esc(m.fila)}</td><td>${esc(m.remetente)}</td><td>${esc((m.destinatarios || []).join(', '))}</td><td>${esc(m.motivo)}</td></tr>`).join('')}</tbody></table>` : '<p class="text-muted mb-0">Fila vazia: todas as mensagens foram entregues ou nenhuma foi enviada.</p>');
  $('versoes').innerHTML = Object.entries(e.versoes).map(([s, vs]) => `<p class="mb-1 mt-2"><strong>${esc(s)}</strong></p>` + (vs.length ? vs.map(v =>
    `<div>#${v.id} ${esc(v.criada)} • ${esc(v.usuario)} • ${v.anterior ?? '?'} → <strong>${v.valor}</strong> • ${esc(v.situacao)}${v.atual ? ' (em vigor)' : ''} • ${esc(v.origem)}${v.motivo ? ' • ' + esc(v.motivo) : ''}
     ${PODE_OPERAR && v.anterior ? `<button class="btn btn-link btn-sm p-0 ms-2" data-rest="${v.id}">restaurar valor anterior (${v.anterior})</button>` : ''}</div>`).join('') : '<div class="text-muted">sem versões</div>')).join('');
  document.querySelectorAll('[data-rest]').forEach(b => b.addEventListener('click', () => restaurar(b.dataset.rest)));
}

let falhas = 0;
async function atualizar() {
  const r = await api('/api/base/estado', { polling: true });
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

function servico(u, a) {
  const rot = { start: 'INICIAR', restart: 'REINICIAR', stop: 'PARAR' }[a];
  const cons = a === 'stop' ? CONSEQ[u] : (a === 'restart' ? 'conexões em andamento caem por alguns segundos.' : 'o serviço volta a aceitar conexões.');
  if (!confirmarAcao(NOMES[u], rot, cons)) return;
  enviar('/api/base/servico', { unidade: u, acao: a, servidor: 'debian' }, 'servicoResult');
}

document.querySelectorAll('[data-cfg]').forEach(b => b.addEventListener('click', () => {
  const s = b.dataset.cfg, v = $(`novo-${s}`).value;
  if (!v) return aviso('cfgResult', 'falha', 'Informe o novo valor.');
  if (!confirmarAcao(NOMES[s === 'ssh' ? 'ssh' : s], `alterar configuração para ${v}`, 'nova versão: validada antes; se a validação ou a verificação falhar, a anterior é mantida/restaurada.')) return;
  enviar('/api/base/config', { servico: s, valor: parseInt(v, 10) }, 'cfgResult');
}));
function restaurar(id) {
  if (!confirmarAcao('configuração', `restaurar o valor anterior da versão #${id}`, 'cria uma nova versão com o valor anterior.')) return;
  enviar(`/api/base/config/${id}/restaurar`, { usar: 'anterior' }, 'cfgResult');
}

document.querySelectorAll('[data-ssh]').forEach(b => b.addEventListener('click', async () => {
  $('sshSaida').classList.add('d-none');
  const t = await enviar('/api/base/ssh', { operacao: b.dataset.ssh }, 'sshResult');
  if (t && t.situacao === 'concluida' && t.resultado && t.resultado.saida !== undefined) { $('sshSaida').classList.remove('d-none'); $('sshSaida').textContent = `# ${t.resultado.alvo} • ${t.resultado.autenticacao}\n${t.resultado.saida}`; }
}));

$('btnHttp').addEventListener('click', async () => {
  const r = await api('/api/base/http');
  if (!r.ok) return avisoResposta('httpResult', r);
  $('httpResult').innerHTML = r.corpo.map(x => `<div><code>${esc(x.url)}</code> → <strong>${esc(x.status ?? 'sem resposta')}</strong> em ${x.ms} ms ${esc(x.servidor || x.erro || '')}</div>`).join('');
});

$('btnFtp').addEventListener('click', async () => {
  aviso('ftpLista', 'carregando', 'listando por FTP…');
  const r = await api('/api/ftp/lista');
  if (!r.ok) return avisoResposta('ftpLista', r);
  $('ftpLista').innerHTML = r.corpo.length ? `<table class="table table-sm"><thead><tr><th>Arquivo</th><th>Bytes</th><th></th></tr></thead><tbody>${r.corpo.map(f =>
    `<tr><td>${esc(f.nome)}</td><td>${f.tamanho}</td><td><a href="/api/ftp/baixar/${encodeURIComponent(f.nome)}">baixar (FTP)</a></td></tr>`).join('')}</tbody></table>` : 'Pasta vazia.';
});

$('formCaixa')?.addEventListener('submit', async ev => {
  ev.preventDefault();
  const r = await api('/api/email/caixa', { metodo: 'POST', dados: { caixa: $('cxNome').value, senha: $('cxSenha').value, pasta: $('cxPasta').value } });
  $('cxSenha').value = '';
  if (!r.ok) return avisoResposta('cxResult', r);
  $('cxResult').innerHTML = r.corpo.mensagens.length ? `<table class="table table-sm"><thead><tr><th>Data</th><th>De</th><th>Para</th><th>Assunto</th></tr></thead><tbody>${r.corpo.mensagens.map(m =>
    `<tr><td>${esc(m.data)}</td><td>${esc(m.de)}</td><td>${esc(m.para)}</td><td>${esc(m.assunto)}</td></tr>`).join('')}</tbody></table>` : 'Nenhuma mensagem.';
});
