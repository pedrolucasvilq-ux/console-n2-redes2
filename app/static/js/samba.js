'use strict';

let ESTADO = null;
let editando = null;
let divergencias = 0;
let ultimaColeta = null;

document.querySelectorAll('.tab-btn').forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll('.tab-section').forEach(s => s.classList.add('d-none'));
  document.getElementById(b.dataset.alvo).classList.remove('d-none');
  document.querySelectorAll('.tab-btn').forEach(x => x.setAttribute('aria-selected', 'false'));
  b.setAttribute('aria-selected', 'true');
  if (b.dataset.alvo === 's-logs') carregarLogs(1);
}));

const $ = id => document.getElementById(id);
const lista = v => (v && v.length ? v.map(esc).join(', ') : '<span class="text-muted">—</span>');
const kib = v => (v / 1024).toFixed(1);

function opcoesPrincipais(sel, selecionados) {
  if (!sel || !ESTADO) return;
  const ops = [...ESTADO.grupos.map(g => '@' + g), ...ESTADO.usuarios.map(u => u.nome)];
  sel.innerHTML = ops.map(o => `<option value="${esc(o)}" ${selecionados && selecionados.includes(o) ? 'selected' : ''}>${esc(o.startsWith('@') ? 'grupo ' + o.slice(1) : o)}</option>`).join('');
}

function render() {
  const e = ESTADO, s = e.servidor || {}, c = e.coleta;
  const desat = c.desatualizado;
  $('cartoesSamba').classList.toggle('desatualizado', desat);
  $('coletaInfo').textContent = `Fonte: ${c.fonte || '-'} • coleta ${idade(c.idade_s)}${desat ? ' • DESATUALIZADO: estado desconhecido (não significa serviço parado)' : ''}${c.erro ? ' • erro da coleta: ' + c.erro : ''}`;
  const estado = desat ? 'desconhecido' : ({ active: 'ativo', inactive: 'inativo', failed: 'falha' }[s.smbd] || 'desconhecido');
  $('smbdEstado').innerHTML = `<span class="estado estado-${estado}">${estado}</span>`;
  $('porta445').textContent = desat ? 'desconhecido' : (s.porta445 ? 'escutando' : 'fechada');
  $('testparm').textContent = desat ? 'desconhecido' : (s.testparm_ok ? 'válida' : 'com erro');
  const atual = e.versoes.find(v => v.atual);
  $('versaoAtual').textContent = atual ? `versão ${atual.numero} em vigor (sha256 ${atual.sha256.slice(0, 12)}…)` : 'nenhuma versão aplicada ainda';
  // Divergencia so conta se persistir em 2 coletas seguidas (logo apos aplicar, a coleta pode ser anterior)
  const diverge = !desat && s.instalado_sha && atual && s.instalado_sha !== atual.sha256 && !e.tarefa_aberta;
  if (c.coletado_em !== ultimaColeta) { divergencias = diverge ? divergencias + 1 : 0; ultimaColeta = c.coletado_em; }
  if (divergencias >= 2) {
    aviso('avisoDivergencia', 'desconhecido', 'O arquivo instalado no servidor difere da versão registrada (alteração manual?). Reaplique ou restaure uma versão.');
  } else {
    $('avisoDivergencia').innerHTML = '';
  }
  if (s.disco) {
    $('discoSamba').textContent = `${s.disco.usado_mb} / ${s.disco.total_mb} MiB`;
    $('discoOpcoes').textContent = s.disco.cotas_ativas ? 'cotas ativas (usrquota, grpquota)' : 'ATENÇÃO: cotas não ativas';
  }
  $('sambaVersao').textContent = s.versao ? `Versão do Samba: ${s.versao}` : '';
  if (e.tarefa_aberta) aviso('avisoGeral', 'pendente', `Tarefa #${e.tarefa_aberta.id} (${e.tarefa_aberta.tipo}) ${NOMES_SITUACAO[e.tarefa_aberta.situacao]}. Novas alterações aguardam.`);

  // compartilhamentos
  const podeCfg = !!$('formComp');
  $('tbComp').innerHTML = e.compartilhamentos.length ? e.compartilhamentos.map(x =>
    `<tr><td class="fw-semibold">${esc(x.nome)}<div class="fonte">${esc(x.comentario)}</div></td><td><code>/srv/arquivos/${esc(x.nome)}</code></td>
     <td>${lista(x.leitura)}</td><td>${lista(x.escrita)}</td><td>${esc(x.criptografia)}</td><td>${x.navegavel ? 'sim' : 'não'}</td>
     <td>${podeCfg ? `<button class="btn btn-outline-primary btn-sm" data-edit="${esc(x.nome)}">Editar</button>
         <button class="btn btn-outline-danger btn-sm" data-del="${esc(x.nome)}">Remover</button>` : ''}</td></tr>`).join('')
    : '<tr><td colspan="7" class="text-muted">Nenhum compartilhamento gerenciado ainda.</td></tr>';
  document.querySelectorAll('[data-edit]').forEach(b => b.addEventListener('click', () => editarComp(b.dataset.edit)));
  document.querySelectorAll('[data-del]').forEach(b => b.addEventListener('click', () => removerComp(b.dataset.del)));
  if (podeCfg && !document.activeElement?.closest('#formComp')) {
    const atualSel = id => Array.from($(id).selectedOptions).map(o => o.value);
    opcoesPrincipais($('cLeitura'), atualSel('cLeitura'));
    opcoesPrincipais($('cEscrita'), atualSel('cEscrita'));
  }

  // usuarios e cotas
  const cotas = Object.fromEntries((s.cotas || []).map(q => [q.usuario, q]));
  $('tbUsr').innerHTML = e.usuarios.length ? e.usuarios.map(u => {
    const q = cotas[u.nome];
    const uso = q ? `${kib(q.usado_kb)} MiB${q.estourou ? ' <span class="badge bg-danger">acima da cota flexível</span>' : ''}` : '<span class="text-muted">sem medição</span>';
    return `<tr><td class="fw-semibold">${esc(u.nome)}</td><td>${lista(u.grupos)}</td>
      <td>${u.habilitado ? '<span class="estado estado-ativo">habilitado</span>' : '<span class="estado estado-falha">desabilitado</span>'}</td>
      <td>${uso}</td><td>${u.cota_soft_mb} / ${u.cota_hard_mb} MiB</td>
      <td>${$('formUsr') ? `<button class="btn btn-outline-primary btn-sm" data-uedit="${esc(u.nome)}">Editar</button>
          <button class="btn btn-outline-secondary btn-sm" data-usenha="${esc(u.nome)}">Senha</button>
          <button class="btn btn-outline-danger btn-sm" data-udel="${esc(u.nome)}">Remover</button>` : ''}</td></tr>`;
  }).join('') : '<tr><td colspan="6" class="text-muted">Nenhum usuário criado pelo console.</td></tr>';
  document.querySelectorAll('[data-uedit]').forEach(b => b.addEventListener('click', () => editarUsr(b.dataset.uedit)));
  document.querySelectorAll('[data-usenha]').forEach(b => b.addEventListener('click', () => senhaUsr(b.dataset.usenha)));
  document.querySelectorAll('[data-udel]').forEach(b => b.addEventListener('click', () => removerUsr(b.dataset.udel)));
  $('listaGrupos').innerHTML = e.grupos.length ? e.grupos.map(g => `<span class="badge bg-secondary me-1">${esc(g)}</span>${$('formGrp') ? `<button class="btn btn-link btn-sm text-danger p-0 me-3" data-gdel="${esc(g)}" aria-label="Remover grupo ${esc(g)}">remover</button>` : ''}`).join('') : '<span class="text-muted">Nenhum grupo.</span>';
  document.querySelectorAll('[data-gdel]').forEach(b => b.addEventListener('click', () => removerGrp(b.dataset.gdel)));
  if ($('uGrupos') && !document.activeElement?.closest('#formUsr')) {
    const sel = Array.from($('uGrupos').selectedOptions).map(o => o.value);
    $('uGrupos').innerHTML = e.grupos.map(g => `<option ${sel.includes(g) ? 'selected' : ''}>${esc(g)}</option>`).join('');
  }

  // sessoes
  $('tbSes').innerHTML = (s.sessoes || []).length ? s.sessoes.map(x => `<tr><td>${esc(x.usuario)}</td><td>${esc(x.maquina)}</td><td>${esc(x.dialeto)}</td><td>${esc(x.cifra || '—')}</td><td>${esc(x.assinatura || '—')}</td></tr>`).join('') : '<tr><td colspan="5" class="text-muted">Nenhuma sessão.</td></tr>';
  $('tbCon').innerHTML = (s.conexoes || []).length ? s.conexoes.map(x => `<tr><td>${esc(x.compartilhamento)}</td><td>${esc(x.maquina)}</td><td>${esc(x.desde)}</td><td>${esc(x.cifra || '—')}</td></tr>`).join('') : '<tr><td colspan="4" class="text-muted">Nenhuma conexão.</td></tr>';

  // teste
  if ($('tUsr') && !document.activeElement?.closest('#formTeste')) {
    const u = $('tUsr').value, c2 = $('tComp').value;
    $('tUsr').innerHTML = e.usuarios.map(x => `<option ${x.nome === u ? 'selected' : ''}>${esc(x.nome)}</option>`).join('');
    $('tComp').innerHTML = e.compartilhamentos.map(x => `<option ${x.nome === c2 ? 'selected' : ''}>${esc(x.nome)}</option>`).join('');
  }

  // versoes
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
  const r = await api('/api/samba/estado', { polling: true });
  if (!r.ok) {
    falhas++;
    if (falhas >= 3) aviso('avisoGeral', 'indisponivel', `${falhas} ciclos sem resposta do console. Dados desatualizados; estado do serviço desconhecido.`);
    return;
  }
  if (falhas >= 3) $('avisoGeral').innerHTML = '';
  falhas = 0;
  ESTADO = r.corpo;
  if (!ESTADO.tarefa_aberta && $('avisoGeral').textContent.includes('Novas alterações aguardam')) $('avisoGeral').innerHTML = '';
  render();
}
setInterval(atualizar, 5000);
atualizar();

async function enviar(url, dados, alvo) {
  const r = await api(url, { metodo: 'POST', dados: { ...dados, chave: novaChave() } });
  if (!r.ok) { avisoResposta(alvo, r); return; }
  await acompanharTarefa(r.corpo.tarefa, alvo, () => atualizar());
}

// ---------------------------------------------------------------- servico
document.querySelectorAll('[data-servico]').forEach(b => b.addEventListener('click', () => {
  const acao = b.dataset.servico;
  const desc = { start: ['INICIAR', 'smbd e nmbd passam a aceitar conexões SMB.'],
    restart: ['REINICIAR', 'todas as sessões SMB abertas são derrubadas e reconectadas; transferências em andamento podem falhar.'],
    stop: ['PARAR', 'o compartilhamento de arquivos fica indisponível para todos os clientes até ser iniciado de novo.'] }[acao];
  if (!confirmarAcao('Samba (smbd + nmbd)', desc[0], desc[1])) return;
  enviar('/api/samba/servico', { acao, servidor: 'debian' }, 'servicoResult');
}));

// ---------------------------------------------------------------- compartilhamentos
function editarComp(nome) {
  const c = ESTADO.compartilhamentos.find(x => x.nome === nome);
  $('cNome').value = c.nome; $('cNome').readOnly = true; $('cComentario').value = c.comentario;
  $('cCripto').value = c.criptografia; $('cNav').checked = c.navegavel;
  opcoesPrincipais($('cLeitura'), c.leitura); opcoesPrincipais($('cEscrita'), c.escrita);
  $('cNome').focus();
}
$('formComp')?.addEventListener('submit', async ev => {
  ev.preventDefault();
  const dados = { nome: $('cNome').value.trim(), comentario: $('cComentario').value.trim(), criptografia: $('cCripto').value,
    navegavel: $('cNav').checked, leitura: Array.from($('cLeitura').selectedOptions).map(o => o.value),
    escrita: Array.from($('cEscrita').selectedOptions).map(o => o.value) };
  if (!confirmarAcao('Samba (configuração)', `salvar compartilhamento "${dados.nome}"`, 'nova versão da configuração; é validada antes e o smbd recarrega sem derrubar sessões.')) return;
  await enviar('/api/samba/compartilhamentos', dados, 'compResult');
  $('cNome').readOnly = false;
});
function removerComp(nome) {
  if (!confirmarAcao('Samba (configuração)', `remover compartilhamento "${nome}"`, 'o compartilhamento deixa de ser oferecido; a pasta e os arquivos permanecem no disco.')) return;
  enviar(`/api/samba/compartilhamentos/${encodeURIComponent(nome)}/remover`, {}, 'compResult');
}

// ---------------------------------------------------------------- usuarios e grupos
function limparUsr() {
  editando = null; $('formUsr').reset(); $('uNome').readOnly = false; $('uSenha').disabled = false;
  $('tituloUsr').textContent = 'Criar usuário'; $('uBotao').textContent = 'Criar'; $('uCancelar').classList.add('d-none');
}
function editarUsr(nome) {
  const u = ESTADO.usuarios.find(x => x.nome === nome);
  editando = nome; $('uNome').value = nome; $('uNome').readOnly = true; $('uSenha').value = ''; $('uSenha').disabled = true;
  $('uSoft').value = u.cota_soft_mb; $('uHard').value = u.cota_hard_mb; $('uHab').checked = u.habilitado;
  Array.from($('uGrupos').options).forEach(o => { o.selected = u.grupos.includes(o.value); });
  $('tituloUsr').textContent = `Alterar usuário ${nome}`; $('uBotao').textContent = 'Salvar'; $('uCancelar').classList.remove('d-none');
}
$('uCancelar')?.addEventListener('click', limparUsr);
$('formUsr')?.addEventListener('submit', async ev => {
  ev.preventDefault();
  const dados = { nome: $('uNome').value.trim().toLowerCase(), grupos: Array.from($('uGrupos').selectedOptions).map(o => o.value),
    cota_soft_mb: parseInt($('uSoft').value, 10), cota_hard_mb: parseInt($('uHard').value, 10), habilitado: $('uHab').checked };
  if (editando) {
    if (!confirmarAcao('Samba (usuários)', `alterar usuário "${editando}"`, dados.habilitado ? 'grupos e cotas passam a valer imediatamente.' : 'usuário DESABILITADO: novas autenticações serão negadas.')) return;
    await enviar(`/api/samba/usuarios/${encodeURIComponent(editando)}`, dados, 'usrResult');
  } else {
    dados.senha = $('uSenha').value;
    if (!confirmarAcao('Samba (usuários)', `criar usuário "${dados.nome}"`, 'cria conta Linux sem login (nologin), senha SMB e cota no disco de arquivos.')) return;
    await enviar('/api/samba/usuarios', dados, 'usrResult');
  }
  limparUsr();
});
function senhaUsr(nome) {
  const s = window.prompt(`Nova senha SMB para ${nome} (8 a 64 caracteres):`);
  if (!s) return;
  enviar(`/api/samba/usuarios/${encodeURIComponent(nome)}/senha`, { senha: s }, 'usrResult');
}
function removerUsr(nome) {
  if (!confirmarAcao('Samba (usuários)', `remover usuário "${nome}"`, 'a conta e a senha SMB são removidas; arquivos do usuário permanecem no disco (sem dono nomeado).')) return;
  enviar(`/api/samba/usuarios/${encodeURIComponent(nome)}/remover`, {}, 'usrResult');
}
$('formGrp')?.addEventListener('submit', async ev => {
  ev.preventDefault();
  await enviar('/api/samba/grupos', { nome: $('gNome').value.trim().toLowerCase() }, 'grpResult');
  $('gNome').value = '';
});
function removerGrp(nome) {
  if (!confirmarAcao('Samba (grupos)', `remover grupo "${nome}"`, 'o grupo deixa de existir no sistema.')) return;
  enviar(`/api/samba/grupos/${encodeURIComponent(nome)}/remover`, {}, 'grpResult');
}

// ---------------------------------------------------------------- teste de acesso
$('formTeste')?.addEventListener('submit', async ev => {
  ev.preventDefault();
  const dados = { usuario: $('tUsr').value, senha: $('tSenha').value, compartilhamento: $('tComp').value, acao: $('tAcao').value };
  $('tSenha').value = '';
  const r = await api('/api/samba/testar', { metodo: 'POST', dados: { ...dados, chave: novaChave() } });
  if (!r.ok) return avisoResposta('testeResult', r);
  const t = await acompanharTarefa(r.corpo.tarefa, 'testeResult');
  if (t && t.situacao === 'concluida') {
    const res = t.resultado;
    const ok = res.resultado === 'permitido';
    $('testeResult').innerHTML = `<div class="alert alert-${ok ? 'success' : 'warning'}"><strong>Acesso ${esc(res.resultado.toUpperCase())}</strong>:
      usuário <code>${esc(res.usuario)}</code>, compartilhamento <code>${esc(res.compartilhamento)}</code>, ação <code>${esc(res.acao)}</code>.
      Status SMB: ${res.status_smb.length ? res.status_smb.map(x => `<code>${esc(x)}</code>`).join(' ') : 'nenhum erro'} (tarefa #${t.id}).
      <div class="fonte">${esc(res.observacao)}</div></div>`;
  }
});

// ---------------------------------------------------------------- versoes
async function verVersao(n) {
  const r = await api(`/api/samba/versoes/${n}`);
  if (!r.ok) return avisoResposta('verResult', r);
  $('verConteudo').classList.remove('d-none');
  $('verConteudo').textContent = `# versão ${r.corpo.numero} • ${r.corpo.situacao} • sha256 ${r.corpo.sha256}\n${r.corpo.conteudo}`;
}
function restaurar(n) {
  if (!confirmarAcao('Samba (configuração)', `restaurar a versão ${n}`, 'é criada uma NOVA versão com o conteúdo da versão escolhida, validada e aplicada.')) return;
  enviar(`/api/samba/versoes/${n}/restaurar`, {}, 'verResult');
}

// ---------------------------------------------------------------- logs
async function carregarLogs(pagina) {
  const r = await api(`/api/samba/logs?q=${encodeURIComponent($('lQ').value)}&pagina=${pagina}`);
  if (!r.ok) return avisoResposta('logsBox', r);
  $('logsInfoS').textContent = `${r.corpo.total} linha(s) • coleta ${idade(r.corpo.idade_s)}${r.corpo.desatualizado ? ' • DESATUALIZADO' : ''}`;
  $('logsBox').textContent = r.corpo.linhas.length ? r.corpo.linhas.join('\n') : 'Nenhuma linha para este filtro.';
  paginador($('logsPagS'), r.corpo.pagina, r.corpo.paginas, carregarLogs);
}
$('formLogs').addEventListener('submit', ev => { ev.preventDefault(); carregarLogs(1); });
