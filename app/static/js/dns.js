'use strict';
const $ = id => document.getElementById(id);
let ESTADO = null;
let editando = null;

document.querySelectorAll('.tab-btn').forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll('.tab-section').forEach(s => s.classList.add('d-none'));
  $(b.dataset.alvo).classList.remove('d-none');
  document.querySelectorAll('.tab-btn').forEach(x => x.setAttribute('aria-selected', 'false'));
  b.setAttribute('aria-selected', 'true');
  if (b.dataset.alvo === 'd-logs') carregarLogs(1);
}));

function render() {
  const e = ESTADO, s = e.servidor || {}, c = e.coleta, desat = c.desatualizado;
  $('cartoesDns').classList.toggle('desatualizado', desat);
  $('coletaInfo').textContent = `Fonte: ${c.fonte || '-'} • coleta ${idade(c.idade_s)}${desat ? ' • DESATUALIZADO: estado desconhecido (não significa serviço parado)' : ''}${c.erro ? ' • erro: ' + c.erro : ''}`;
  const est = desat ? 'desconhecido' : ({ active: 'ativo', inactive: 'inativo', failed: 'falha' }[s.named] || 'desconhecido');
  $('namedEstado').innerHTML = `<span class="estado estado-${est}">${est}</span>`;
  $('porta53').textContent = desat ? 'desconhecido' : `UDP ${s.porta53_udp ? 'sim' : 'não'} • TCP ${s.porta53_tcp ? 'sim' : 'não'}`;
  $('escutando').textContent = (s.escutando || []).join(' ');
  $('checkconf').textContent = desat ? 'desconhecido' : (s.checkconf_ok ? 'válida' : 'com erro');
  const atual = e.versoes.find(v => v.atual);
  $('versaoAtual').textContent = atual ? `v${atual.numero}` : 'nenhuma';
  $('serialAtual').textContent = atual ? `serial ${atual.serial}` : 'zonas ainda não aplicadas pelo console';
  $('bindVersao').textContent = s.versao || '';
  $('tbZonas').innerHTML = (s.zonas || []).map(z => `<tr><td><code>${esc(z.zona)}</code></td><td><code>${esc(z.arquivo)}</code></td>
    <td>${esc(z.serial_servido ?? 'sem resposta')}</td><td>${z.arquivo_valido ? 'sim' : 'não'} <span class="fonte">${esc(z.validacao)}</span></td></tr>`).join('');
  if ($('blocoInicial')) $('blocoInicial').classList.toggle('d-none', e.aplicada);
  if (e.tarefa_aberta) aviso('avisoGeral', 'pendente', `Tarefa #${e.tarefa_aberta.id} (${e.tarefa_aberta.tipo}) ${NOMES_SITUACAO[e.tarefa_aberta.situacao]}.`);
  else if ($('avisoGeral').textContent.includes('Tarefa #')) $('avisoGeral').innerHTML = '';

  const podeCfg = !!$('formReg');
  $('tbReg').innerHTML = e.registros.length ? e.registros.map(r =>
    `<tr><td class="fw-semibold">${esc(r.nome)}</td><td>${esc(r.tipo)}</td><td><code>${esc(r.valor)}</code></td><td>${r.prioridade ?? ''}</td>
     <td>${r.ttl}</td><td>${r.ptr ? 'sim' : ''}</td>
     <td>${podeCfg ? `<button class="btn btn-outline-primary btn-sm" data-edit="${esc(r.chave)}">Editar</button>
        <button class="btn btn-outline-danger btn-sm" data-del="${esc(r.chave)}">Remover</button>` : ''}</td></tr>`).join('')
    : '<tr><td colspan="7" class="text-muted">Nenhum registro aplicado ainda.</td></tr>';
  document.querySelectorAll('[data-edit]').forEach(b => b.addEventListener('click', () => editar(b.dataset.edit)));
  document.querySelectorAll('[data-del]').forEach(b => b.addEventListener('click', () => remover(b.dataset.del)));

  $('tbVer').innerHTML = e.versoes.length ? e.versoes.map(v =>
    `<tr><td>${v.numero}${v.atual ? ' <span class="badge bg-success">em vigor</span>' : ''}</td><td>${v.serial}</td><td>${esc(v.situacao)}</td>
     <td>${esc(v.origem)}</td><td>${esc(v.usuario)}</td><td>${esc(v.criada)}</td><td class="small">${esc(v.motivo || '')}</td>
     <td><button class="btn btn-outline-secondary btn-sm" data-vver="${v.numero}">Ver</button>
     ${podeCfg && !v.atual && v.situacao === 'aplicada' ? `<button class="btn btn-outline-warning btn-sm" data-vrest="${v.numero}">Restaurar</button>` : ''}</td></tr>`).join('')
    : '<tr><td colspan="8" class="text-muted">Nenhuma versão.</td></tr>';
  document.querySelectorAll('[data-vver]').forEach(b => b.addEventListener('click', () => verVersao(b.dataset.vver)));
  document.querySelectorAll('[data-vrest]').forEach(b => b.addEventListener('click', () => restaurar(b.dataset.vrest)));
}

let falhas = 0;
async function atualizar() {
  const r = await api('/api/dns/estado', { polling: true });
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

$('btnInicial')?.addEventListener('click', () => {
  if (!confirmarAcao('BIND 9 (zonas)', 'aplicar a configuração inicial', 'as zonas empresa.test e a reversa passam a responder os registros propostos.')) return;
  enviar('/api/dns/inicializar', {}, 'servicoResult');
});

document.querySelectorAll('[data-servico]').forEach(b => b.addEventListener('click', () => {
  const acao = b.dataset.servico;
  const d = { start: ['INICIAR', 'o servidor volta a responder consultas DNS.'],
    restart: ['REINICIAR', 'consultas falham por alguns segundos e o cache é esvaziado.'],
    stop: ['PARAR', 'os clientes deixam de resolver nomes internos (site, mail, console) até o serviço voltar.'] }[acao];
  if (!confirmarAcao('BIND 9 (named)', d[0], d[1])) return;
  enviar('/api/dns/servico', { acao, servidor: 'debian' }, 'servicoResult');
}));

function limpar() {
  editando = null; $('formReg').reset(); $('rTtl').value = 300;
  $('tituloReg').textContent = 'Criar registro'; $('rCancelar').classList.add('d-none');
}
function editar(ch) {
  const r = ESTADO.registros.find(x => x.chave === ch);
  editando = ch; $('rNome').value = r.nome; $('rTipo').value = r.tipo; $('rValor').value = r.valor;
  $('rPrio').value = r.prioridade ?? ''; $('rTtl').value = r.ttl; $('rPtr').checked = r.ptr;
  $('tituloReg').textContent = `Alterar ${r.nome} ${r.tipo}`; $('rCancelar').classList.remove('d-none'); $('rNome').focus();
}
$('rCancelar')?.addEventListener('click', limpar);
$('formReg')?.addEventListener('submit', async ev => {
  ev.preventDefault();
  const dados = { nome: $('rNome').value.trim(), tipo: $('rTipo').value, valor: $('rValor').value.trim(),
    prioridade: $('rPrio').value, ttl: parseInt($('rTtl').value, 10), ptr: $('rPtr').checked };
  if (editando) dados.substituir = editando;
  if (!confirmarAcao('BIND 9 (zona empresa.test)', `${editando ? 'alterar' : 'criar'} ${dados.nome} ${dados.tipo} ${dados.valor}`,
    'nova versão das zonas com serial novo; validada com named-checkzone antes de carregar.')) return;
  const t = await enviar('/api/dns/registros', dados, 'regResult');
  if (t && t.situacao === 'concluida') limpar();
});
function remover(ch) {
  const r = ESTADO.registros.find(x => x.chave === ch);
  if (!confirmarAcao('BIND 9 (zona empresa.test)', `remover ${r.nome} ${r.tipo} ${r.valor}`, 'o nome deixa de resolver (resposta NXDOMAIN se for o único registro).')) return;
  enviar(`/api/dns/registros/${encodeURIComponent(ch)}/remover`, {}, 'regResult');
}

$('formCons').addEventListener('submit', async ev => {
  ev.preventDefault();
  aviso('consStatus', 'carregando', 'consultando…');
  const r = await api('/api/dns/consultar', { metodo: 'POST', dados: { nome: $('cNome').value.trim(), tipo: $('cTipo').value, tcp: $('cTcp').checked } });
  if (!r.ok) return avisoResposta('consStatus', r);
  const st = r.corpo.status;
  aviso('consStatus', st === 'NOERROR' ? 'concluida' : (st ? 'falha' : 'indisponivel'), `status ${st || 'sem resposta'} • ${r.corpo.comando}`);
  $('consSaida').classList.remove('d-none'); $('consSaida').textContent = r.corpo.saida;
});

async function verVersao(n) {
  const r = await api(`/api/dns/versoes/${n}`);
  if (!r.ok) return avisoResposta('verResult', r);
  $('verConteudo').classList.remove('d-none');
  $('verConteudo').textContent = `# versão ${r.corpo.numero} • serial ${r.corpo.serial} • ${r.corpo.situacao}\n\n${r.corpo.direta}\n${r.corpo.reversa}`;
}
function restaurar(n) {
  if (!confirmarAcao('BIND 9 (zonas)', `restaurar a versão ${n}`, 'é criada uma NOVA versão, com serial maior, com os registros da versão escolhida.')) return;
  enviar(`/api/dns/versoes/${n}/restaurar`, {}, 'verResult');
}

async function carregarLogs(pagina) {
  const r = await api(`/api/dns/logs?q=${encodeURIComponent($('lQ').value)}&pagina=${pagina}`);
  if (!r.ok) return avisoResposta('logsBox', r);
  $('logsInfo').textContent = `${r.corpo.total} linha(s) • coleta ${idade(r.corpo.idade_s)}${r.corpo.desatualizado ? ' • DESATUALIZADO' : ''}`;
  $('logsBox').textContent = r.corpo.linhas.length ? r.corpo.linhas.join('\n') : 'Nenhuma linha.';
  paginador($('logsPag'), r.corpo.pagina, r.corpo.paginas, carregarLogs);
}
$('formLogs').addEventListener('submit', ev => { ev.preventDefault(); carregarLogs(1); });
