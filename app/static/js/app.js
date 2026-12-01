// Funcoes comuns do console. Sem scripts inline (CSP: script-src 'self').
'use strict';

const CSRF = document.querySelector('meta[name="csrf"]')?.content || '';
const SERVIDOR = document.querySelector('meta[name="servidor"]')?.content || 'debian';

function esc(v) {
  return String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function novaChave() {
  if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
  const b = new Uint8Array(16); crypto.getRandomValues(b);
  return Array.from(b, x => x.toString(16).padStart(2, '0')).join('');
}

async function api(url, { metodo = 'GET', dados = null, polling = false, form = null } = {}) {
  const h = { 'X-CSRF-Token': CSRF };
  if (polling) h['X-Polling'] = '1';
  let body = null;
  if (form) body = form;
  else if (dados !== null) { h['Content-Type'] = 'application/json'; body = JSON.stringify(dados); }
  let r;
  try {
    r = await fetch(url, { method: metodo, headers: h, body, credentials: 'same-origin' });
  } catch (e) {
    return { ok: false, status: 0, corpo: { erro: 'Sem comunicação com o console (rede ou servidor indisponível).' } };
  }
  if (r.status === 401) { // sessao expirada: volta ao login sem repetir a acao pendente
    window.location.href = '/login?expirada=1';
    return { ok: false, status: 401, corpo: {} };
  }
  let corpo = {};
  try { corpo = await r.json(); } catch (e) { corpo = { erro: `Resposta inesperada (HTTP ${r.status}).` }; }
  return { ok: r.ok, status: r.status, corpo };
}

// Estados de feedback: carregando, vazio, indisponivel, nao_autorizado, pendente, concluida, falha, desconhecido
const ESTILO = {
  carregando: ['secondary', 'Carregando…'], vazio: ['light', 'Nada para mostrar.'],
  indisponivel: ['warning', 'Indisponível'], nao_autorizado: ['danger', 'Não autorizado'],
  pendente: ['info', 'Ação pendente'], concluida: ['success', 'Concluída'], falha: ['danger', 'Falha'],
  desconhecido: ['warning', 'Resultado desconhecido'],
};

function aviso(alvo, estado, texto) {
  const el = typeof alvo === 'string' ? document.getElementById(alvo) : alvo;
  if (!el) return;
  const [cor, rotulo] = ESTILO[estado] || ['secondary', estado];
  el.innerHTML = `<div class="alert alert-${cor} py-2 mb-0" role="status"><strong>${esc(rotulo)}:</strong> ${texto ? esc(texto) : ''}</div>`;
}

function avisoResposta(alvo, r) {
  if (r.status === 403) return aviso(alvo, 'nao_autorizado', r.corpo.erro);
  if (r.status === 0) return aviso(alvo, 'indisponivel', r.corpo.erro);
  return aviso(alvo, 'falha', r.corpo.erro || `HTTP ${r.status}`);
}

const NOMES_SITUACAO = {
  solicitada: 'solicitada', em_execucao: 'em execução', concluida: 'concluída', falha: 'falha', desconhecido: 'resultado desconhecido',
};

function badgeSituacao(s) {
  const cor = { solicitada: 'secondary', em_execucao: 'info', concluida: 'success', falha: 'danger', desconhecido: 'warning' }[s] || 'secondary';
  return `<span class="badge bg-${cor}">${esc(NOMES_SITUACAO[s] || s)}</span>`;
}

// Acompanha uma tarefa ate um estado terminal. Sucesso so e mostrado apos confirmacao do worker.
async function acompanharTarefa(id, alvo, aoTerminar) {
  const el = typeof alvo === 'string' ? document.getElementById(alvo) : alvo;
  let tentativas = 0;
  for (;;) {
    const r = await api(`/api/tarefas/${id}`, { polling: true });
    if (!r.ok) { avisoResposta(el, r); return null; }
    const t = r.corpo;
    if (t.situacao === 'concluida') {
      aviso(el, 'concluida', `Tarefa #${t.id} (${t.tipo}) confirmada em ${t.duracao_ms ?? '?'} ms.`);
      if (aoTerminar) aoTerminar(t);
      return t;
    }
    if (t.situacao === 'falha') {
      aviso(el, 'falha', `Tarefa #${t.id}: ${t.erro || 'erro sem detalhe'}`);
      if (aoTerminar) aoTerminar(t);
      return t;
    }
    if (t.situacao === 'desconhecido') aviso(el, 'desconhecido', `Tarefa #${t.id}: ${t.erro || ''} Aguardando reconciliação…`);
    else aviso(el, 'pendente', `Tarefa #${t.id} ${NOMES_SITUACAO[t.situacao]}…`);
    tentativas++;
    await new Promise(res => setTimeout(res, tentativas < 20 ? 1000 : 3000));
    if (tentativas > 200) { aviso(el, 'desconhecido', `Tarefa #${t.id} ainda aberta; consulte a página Tarefas.`); return t; }
  }
}

function confirmarAcao(servico, acao, consequencia) {
  return window.confirm(`Servidor: ${SERVIDOR}\nServiço: ${servico}\nAção: ${acao}\n\nConsequência: ${consequencia}\n\nConfirmar?`);
}

function idade(seg) {
  if (seg === null || seg === undefined) return 'nunca';
  if (seg < 60) return `há ${Math.round(seg)} s`;
  return `há ${Math.round(seg / 60)} min`;
}

function paginador(el, pagina, paginas, irPara) {
  el.innerHTML = `<button class="btn btn-outline-secondary btn-sm" ${pagina <= 1 ? 'disabled' : ''} data-p="${pagina - 1}">‹ Anterior</button>
    <span class="mx-2 small">Página ${pagina} de ${paginas}</span>
    <button class="btn btn-outline-secondary btn-sm" ${pagina >= paginas ? 'disabled' : ''} data-p="${pagina + 1}">Próxima ›</button>`;
  el.querySelectorAll('button[data-p]').forEach(b => b.addEventListener('click', () => irPara(parseInt(b.dataset.p, 10))));
}
