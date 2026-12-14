'use strict';
const $ = id => document.getElementById(id);
let ESTADO = null;
let ACESSO_ID = null;   // instancia cujos dados de acesso estao na tela
const ROTULO = { solicitada: 'solicitada', em_criacao: 'em criação', iniciando: 'iniciando', disponivel: 'disponível',
  desligada: 'desligada', falha: 'falha', em_exclusao: 'em exclusão' };
const COR = { disponivel: 'ativo', desligada: 'inativo', falha: 'falha', em_criacao: 'desconhecido', iniciando: 'desconhecido',
  solicitada: 'desconhecido', em_exclusao: 'desconhecido' };

function limparAcesso() { ACESSO_ID = null; $('acessoBox').innerHTML = ''; }

function render() {
  const e = ESTADO, c = e.coleta, desat = c.desatualizado;
  // D-10: a senha nao fica na tela se a instancia deixou de estar disponivel (excluida, desligada, em acao)
  if (ACESSO_ID !== null) {
    const ai = e.instancias.find(x => String(x.id) === String(ACESSO_ID));
    if (!ai || ai.estado !== 'disponivel' || ai.tarefa_aberta) limparAcesso();
  }
  $('cartoesLab').classList.toggle('desatualizado', desat);
  $('capMem').textContent = `${e.reservado.memoria_mb} / ${e.capacidade.memoria_mb} MiB`;
  $('capCpu').textContent = `${e.reservado.cpus} / ${e.capacidade.cpus} vCPU reservadas (política, não consumo)`;
  if (e.host && !desat) {
    $('hostMem').textContent = `${e.host.memoria_livre_mb} / ${e.host.memoria_total_mb} MiB`;
    $('hostCpu').textContent = `CPU do host ${e.host.cpu_uso_pct}% • disco livre ${e.host.disco_livre_gb} GB • ${e.host.fonte}`;
  } else { $('hostMem').textContent = 'desconhecido'; $('hostCpu').textContent = 'sem coleta recente do agente'; }
  $('minhaCota').textContent = `${e.minha_cota.instancias} inst. / ${e.minha_cota.memoria_mb} MiB`;
  $('agente').innerHTML = desat ? '<span class="estado estado-falha">sem resposta</span>' : '<span class="estado estado-ativo">respondendo</span>';
  $('vbox').textContent = desat ? (c.erro || 'agente inacessível: nenhuma ação nova será executada') : `VirtualBox ${e.virtualbox || '?'}`;
  $('coletaInfo').textContent = `Fonte: ${c.fonte || '-'} • coleta ${idade(c.idade_s)}${desat ? ' • DESATUALIZADO' : ''}`;
  if (e.imagem_base) $('baseEstado').textContent = `No host: ${e.imagem_base.nome} ${e.imagem_base.existe ? 'presente' : 'AUSENTE'}, estado ${e.imagem_base.estado}, snapshot ${e.imagem_base.snapshot}, versão ${e.imagem_base.versao}.`;

  $('tbInst').innerHTML = e.instancias.length ? e.instancias.map(i => {
    const ocupada = !!i.tarefa_aberta;
    const botoes = [];
    if (!ocupada && i.estado === 'disponivel') botoes.push(`<button class="btn btn-success btn-sm" data-acesso="${i.id}">Acessar</button>`, `<button class="btn btn-outline-warning btn-sm" data-acao="desligar" data-id="${i.id}">Desligar</button>`);
    if (!ocupada && i.estado === 'desligada') botoes.push(`<button class="btn btn-outline-success btn-sm" data-acao="iniciar" data-id="${i.id}">Iniciar</button>`);
    if (!ocupada && ['disponivel', 'desligada', 'falha'].includes(i.estado)) botoes.push(`<button class="btn btn-outline-danger btn-sm" data-acao="excluir" data-id="${i.id}">Excluir</button>`);
    const eventos = i.eventos.map(v => `${esc(v.instante.slice(11, 19))} ${esc(v.de || '—')} → ${esc(v.para)}: ${esc(v.detalhe)}`).join('\n');
    return `<tr><td class="fw-semibold">${esc(i.nome)}<div class="fonte">${esc(i.imagem)}${i.uuid ? ' • ' + esc(i.uuid.slice(0, 8)) : ''}</div>
      <details class="small"><summary>transições</summary><pre class="small mb-0">${eventos}</pre></details></td>
      <td>${esc(i.dono)}</td><td>${esc(i.perfil)}: ${i.cpus} vCPU / ${i.memoria_mb} MiB</td>
      <td class="small">CPU ${i.cpu_medida_pct != null ? i.cpu_medida_pct + '%' : '—'}<div class="fonte">RAM real: ver queda da "RAM livre" do host • host: ${esc(i.host_estado)}</div></td>
      <td><span class="estado estado-${COR[i.estado] || 'desconhecido'}">${esc(ROTULO[i.estado] || i.estado)}</span>${ocupada ? `<div class="fonte">tarefa #${i.tarefa_aberta.id} ${esc(NOMES_SITUACAO[i.tarefa_aberta.situacao])}</div>` : ''}${i.erro ? `<div class="fonte text-danger">${esc(i.erro)}</div>` : ''}</td>
      <td>${esc(i.ip || '—')}</td><td>${i.pronta_em_s != null ? i.pronta_em_s + ' s' : '—'}</td><td class="d-flex flex-wrap gap-1">${botoes.join('')}</td></tr>`;
  }).join('') : '<tr><td colspan="8" class="text-muted">Nenhuma instância.</td></tr>';
  document.querySelectorAll('[data-acao]').forEach(b => b.addEventListener('click', () => acao(b.dataset.acao, b.dataset.id)));
  document.querySelectorAll('[data-acesso]').forEach(b => b.addEventListener('click', () => acesso(b.dataset.acesso)));
}

let falhas = 0;
async function atualizar() {
  const r = await api('/api/lab/estado', { polling: true });
  if (!r.ok) { if (++falhas >= 3) aviso('avisoGeral', 'indisponivel', `${falhas} ciclos sem resposta; dados desatualizados.`); return; }
  falhas = 0; ESTADO = r.corpo; render();
}
setInterval(atualizar, 4000);
atualizar();

$('formSolicitar')?.addEventListener('submit', async ev => {
  ev.preventDefault();
  const perfil = $('sPerfil').value;
  if (!confirmarAcao('Laboratório virtual (VirtualBox no host)', `criar desktop com perfil ${perfil}`, 'reserva CPU/RAM agora, clona a imagem-base e liga a VM; leva de 1 a 3 minutos até o desktop ficar disponível.')) return;
  const r = await api('/api/lab/instancias', { metodo: 'POST', dados: { perfil, chave: novaChave() } });
  if (!r.ok) return avisoResposta('solicitarResult', r);
  acompanharTarefa(r.corpo.tarefa, 'solicitarResult', () => atualizar());
});

const CONSEQ = {
  iniciar: ['INICIAR', 'reserva CPU/RAM de novo e liga a VM; o acesso volta quando o RDP responder.'],
  desligar: ['DESLIGAR', 'a sessão remota é encerrada; arquivos salvos em /home/aluno permanecem no disco; CPU/RAM são liberadas.'],
  excluir: ['EXCLUIR', 'a VM e o disco DESTA instância são apagados, inclusive arquivos do aluno. A imagem-base não é afetada. Não há como desfazer.'],
};
async function acao(tipo, id) {
  const i = ESTADO.instancias.find(x => String(x.id) === String(id));
  if (!confirmarAcao(`Laboratório virtual • ${i.nome}`, CONSEQ[tipo][0], CONSEQ[tipo][1])) return;
  if (String(id) === String(ACESSO_ID)) limparAcesso();
  const r = await api(`/api/lab/instancias/${id}/${tipo}`, { metodo: 'POST', dados: { chave: novaChave() } });
  if (!r.ok) return avisoResposta('acaoResult', r);
  acompanharTarefa(r.corpo.tarefa, 'acaoResult', () => atualizar());
}

async function acesso(id) {
  const r = await api(`/api/lab/instancias/${id}/acesso`, { metodo: 'POST', dados: {} });
  if (!r.ok) return avisoResposta('acessoBox', r);
  const a = r.corpo;
  ACESSO_ID = id;
  $('acessoBox').innerHTML = `<div class="alert alert-success"><strong>Dados de acesso (RDP)</strong><br>
    Endereço: <code>${esc(a.endereco)}:${a.porta}</code> • Usuário: <code>${esc(a.usuario)}</code> • Senha: <code>${esc(a.senha)}</code><br>
    No Ubuntu: <code>${esc(a.cliente)}</code> (ou abra o Remmina, protocolo RDP).<div class="fonte">A liberação foi registrada na auditoria (sem a senha).</div></div>`;
}
