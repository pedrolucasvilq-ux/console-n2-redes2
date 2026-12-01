"""Validacao e geracao da configuracao do Samba (requisito RF-SMB-02/03) e politica do script privilegiado."""
import pytest

from app.samba import config
from conftest import carregar_script

USUARIOS = {'ana', 'bruno'}
GRUPOS = {'smb-projetos'}


def comp(**kw):
    base = {'nome': 'projetos', 'comentario': 'Pasta do projeto', 'leitura': ['bruno'],
            'escrita': ['ana', '@smb-projetos'], 'navegavel': True, 'criptografia': 'desired'}
    base.update(kw)
    return base


def test_compartilhamento_valido_gera_conf_aceita_pela_politica():
    c = config.validar_compartilhamento(comp(), USUARIOS, GRUPOS)
    conf = config.gerar_conf([c], 1)
    assert 'path = /srv/arquivos/projetos' in conf
    assert 'valid users = @smb-projetos ana bruno' in conf
    assert 'write list = @smb-projetos ana' in conf
    assert 'guest ok = no' in conf
    script = carregar_script('console-samba')
    assert script.politica(conf) == []


@pytest.mark.parametrize('campo,valor', [
    ('nome', '../etc'), ('nome', 'homes'), ('nome', 'A'), ('comentario', 'x\n[global]'),
    ('leitura', ['root']), ('escrita', ['@smb-inexistente']), ('criptografia', 'talvez'),
])
def test_entradas_invalidas_sao_recusadas(campo, valor):
    with pytest.raises(config.ErroValidacao):
        config.validar_compartilhamento(comp(**{campo: valor}), USUARIOS, GRUPOS)


def test_sem_nenhum_acesso_e_recusado():
    with pytest.raises(config.ErroValidacao):
        config.validar_compartilhamento(comp(leitura=[], escrita=[]), USUARIOS, GRUPOS)


@pytest.mark.parametrize('linha', [
    '   root preexec = /bin/sh -c id',
    '   path = /etc',
    '   guest ok = yes',
    '   valid users = root',
    '   include = /tmp/x',
    '   comment = %u',
])
def test_politica_do_script_recusa_parametros_perigosos(linha):
    c = config.validar_compartilhamento(comp(), USUARIOS, GRUPOS)
    conf = config.gerar_conf([c], 1).replace('   browseable = yes', linha + '\n   browseable = yes')
    if 'path = /etc' in linha:
        conf = conf.replace('   path = /srv/arquivos/projetos\n', '')
    if 'guest ok = yes' in linha:
        conf = conf.replace('   guest ok = no\n', '')
    script = carregar_script('console-samba')
    assert script.politica(conf), linha


def test_politica_recusa_secao_reservada():
    script = carregar_script('console-samba')
    assert script.politica('[global]\n   path = /srv/arquivos/global\n')


def test_usuario_cotas_e_nomes():
    ok = config.validar_usuario({'nome': 'carla', 'senha': 'Senha1234', 'grupos': ['smb-projetos'],
                                 'cota_soft_mb': 80, 'cota_hard_mb': 100}, GRUPOS, USUARIOS)
    assert ok['nome'] == 'carla' and ok['cota_hard_mb'] == 100
    for ruim in ({'nome': 'root'}, {'nome': 'ana'}, {'cota_soft_mb': 200}, {'cota_hard_mb': 99999},
                 {'senha': 'curta'}, {'grupos': ['smb-nao']}):
        dados = {'nome': 'carla', 'senha': 'Senha1234', 'grupos': [], 'cota_soft_mb': 80, 'cota_hard_mb': 100, **ruim}
        with pytest.raises(config.ErroValidacao):
            config.validar_usuario(dados, GRUPOS, USUARIOS)


def test_estado_normalizado_independe_da_ordem():
    a = config.validar_compartilhamento(comp(nome='aaa'), USUARIOS, GRUPOS)
    b = config.validar_compartilhamento(comp(nome='bbb'), USUARIOS, GRUPOS)
    assert config.gerar_conf([b, a], 2) == config.gerar_conf([a, b], 2)
