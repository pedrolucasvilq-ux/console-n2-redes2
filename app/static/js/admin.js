'use strict';
const $ = id => document.getElementById(id);

// ---------------------------------------------------------------- tarefas
async function carregarTarefas() {
  const r = await api('/api/tarefas', { polling: true });
  if (!r.ok) return avisoResposta($('tbTarefas'), r);
  $('tbTarefas').innerHTML = r.corpo.length ? r.corpo.map(t =>
    `<tr><td>${t.id}</td><td><code>${esc(t.tipo)}</code><div class="fonte">${esc(JSON.stringify(t.parametros))}</div></td>
     <td>${badgeSituacao(t.situacao)}</td><td>${esc(t.usuario)} (${esc(t.papel)})</td><td>${esc(t.criada)}</td>
     <td>${t.duracao_ms ?? '—'} ms</td><td class="small">${esc(t.erro || (t.resultado ? JSON.stringify(t.resultado) : ''))}</td></tr>`).join('')
    : '<tr><td colspan="7" class="text-muted">Nenhuma tarefa.</td></tr>';
}
if ($('tbTarefas')) { carregarTarefas(); setInterval(carregarTarefas, 4000); }

// ---------------------------------------------------------------- auditoria
async function carregarAud(pagina) {
  const p = new URLSearchParams({ pagina, recurso: $('aRecurso').value, resultado: $('aResultado').value, q: $('aQ').value });
  if ($('aUsuario') && $('aUsuario').value) p.set('usuario', $('aUsuario').value);
  const r = await api(`/api/auditoria?${p}`);
  if (!r.ok) return avisoResposta($('tbAud'), r);
  $('audInfo').textContent = `${r.corpo.total} evento(s)`;
  $('tbAud').innerHTML = r.corpo.eventos.length ? r.corpo.eventos.map(e =>
    `<tr><td class="small">${esc(e.instante)}</td><td>${esc(e.usuario)}</td><td>${esc(e.papel)}</td><td>${esc(e.recurso)}</td>
     <td><code>${esc(e.acao)}</code></td><td>${esc(e.resultado)}</td><td class="small"><code>${esc(e.correlacao || '')}</code></td>
     <td class="small">${esc(e.detalhes ? JSON.stringify(e.detalhes) : '')}</td></tr>`).join('')
    : '<tr><td colspan="8" class="text-muted">Nenhum evento para o filtro.</td></tr>';
  paginador($('audPag'), r.corpo.pagina, r.corpo.paginas, carregarAud);
}
if ($('tbAud')) {
  $('formAud').addEventListener('submit', e => { e.preventDefault(); carregarAud(1); });
  carregarAud(1);
}

// ---------------------------------------------------------------- usuarios do console
async function carregarUsuarios() {
  const r = await api('/api/usuarios');
  if (!r.ok) return avisoResposta($('tbUsuarios'), r);
  $('tbUsuarios').innerHTML = r.corpo.map(u =>
    `<tr><td class="fw-semibold">${esc(u.username)}</td>
     <td><label class="visually-hidden" for="p-${u.id}">Perfil</label><select id="p-${u.id}" class="form-select form-select-sm" data-papel="${u.id}">
       ${['Admin', 'Operador', 'Leitor'].map(p => `<option ${p === u.papel ? 'selected' : ''}>${p}</option>`).join('')}</select></td>
     <td><div class="form-check"><input type="checkbox" class="form-check-input" id="e-${u.id}" data-escopo="${u.id}" ${(u.escopo || '').includes('debian') ? 'checked' : ''}>
       <label class="form-check-label" for="e-${u.id}">debian</label></div></td>
     <td>${u.ativo ? '<span class="estado estado-ativo">ativo</span>' : '<span class="estado estado-falha">inativo</span>'}</td>
     <td>${u.sessoes}</td>
     <td><button class="btn btn-sm btn-outline-primary" data-salvar="${u.id}">Salvar</button>
       <button class="btn btn-sm btn-outline-secondary" data-senha="${u.id}">Senha</button>
       <button class="btn btn-sm btn-outline-${u.ativo ? 'danger' : 'success'}" data-ativo="${u.id}" data-valor="${u.ativo ? 0 : 1}">${u.ativo ? 'Desativar' : 'Ativar'}</button></td></tr>`).join('');
  document.querySelectorAll('[data-salvar]').forEach(b => b.addEventListener('click', () => {
    const id = b.dataset.salvar;
    alterar(id, { papel: $(`p-${id}`).value, escopo: $(`e-${id}`).checked ? ['debian'] : [] });
  }));
  document.querySelectorAll('[data-senha]').forEach(b => b.addEventListener('click', () => {
    const s = window.prompt('Nova senha (mínimo 10 caracteres, letras e números):');
    if (s) alterar(b.dataset.senha, { senha: s });
  }));
  document.querySelectorAll('[data-ativo]').forEach(b => b.addEventListener('click', () => {
    if (window.confirm(`${b.dataset.valor === '1' ? 'Ativar' : 'Desativar'} este usuário? Sessões abertas serão encerradas.`))
      alterar(b.dataset.ativo, { ativo: b.dataset.valor === '1' });
  }));
}
async function alterar(id, dados) {
  const r = await api(`/api/usuarios/${id}`, { metodo: 'POST', dados });
  if (!r.ok) return avisoResposta('usuariosResult', r);
  aviso('usuariosResult', 'concluida', 'Usuário atualizado; sessões abertas dele foram encerradas.');
  carregarUsuarios();
}
if ($('tbUsuarios')) {
  carregarUsuarios();
  $('formNovo').addEventListener('submit', async e => {
    e.preventDefault();
    const r = await api('/api/usuarios', { metodo: 'POST', dados: { username: $('nLogin').value, senha: $('nSenha').value,
      papel: $('nPapel').value, escopo: $('nEscopo').checked ? ['debian'] : [] } });
    $('nSenha').value = '';
    if (!r.ok) return avisoResposta('novoResult', r);
    aviso('novoResult', 'concluida', 'Usuário criado.');
    carregarUsuarios();
  });
}
