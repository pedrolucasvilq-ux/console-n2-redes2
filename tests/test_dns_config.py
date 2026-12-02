"""Validacao de registros DNS, geracao das zonas e politica do script privilegiado."""
import shutil
import subprocess
import uuid
from datetime import date

import pytest

from app import db
from app.dns import config
from conftest import carregar_script


def semente():
    return config.validar_conjunto([config.validar_registro(r) for r in config.SEMENTE])


def test_zonas_geradas_tem_soa_ns_mx_ptr_e_passam_na_politica():
    regs = semente()
    direta, reversa = config.gerar_zonas(regs, 2026120201, 1)
    assert 'SOA\tns1.empresa.test. admin.empresa.test. ( 2026120201' in direta
    assert 'mail\t300\tIN\tA\t192.168.100.10' in direta
    assert '@\t300\tIN\tMX\t10 mail.empresa.test.' in direta
    assert 'www\t300\tIN\tCNAME\tsite.empresa.test.' in direta
    assert '10\t300\tIN\tPTR\tservidor.empresa.test.' in reversa
    assert '20\t300\tIN\tPTR\tubuntu.empresa.test.' in reversa
    script = carregar_script('console-dns')
    assert script.politica(direta, 'empresa.test') == []
    assert script.politica(reversa, '100.168.192.in-addr.arpa') == []


@pytest.mark.skipif(not shutil.which('named-checkzone'), reason='named-checkzone ausente neste ambiente')
def test_named_checkzone_aceita(tmp_path):
    direta, reversa = config.gerar_zonas(semente(), 2026120201, 1)
    (tmp_path / 'd').write_text(direta)
    (tmp_path / 'r').write_text(reversa)
    assert subprocess.run(['named-checkzone', 'empresa.test', str(tmp_path / 'd')]).returncode == 0
    assert subprocess.run(['named-checkzone', '100.168.192.in-addr.arpa', str(tmp_path / 'r')]).returncode == 0


@pytest.mark.parametrize('dados', [
    {'nome': 'x', 'tipo': 'A', 'valor': '8.8.8.8'},                 # fora da rede do laboratorio
    {'nome': 'x', 'tipo': 'A', 'valor': '192.168.100.300'},
    {'nome': 'ns1', 'tipo': 'A', 'valor': '192.168.100.10'},        # infraestrutura
    {'nome': 'a b', 'tipo': 'A', 'valor': '192.168.100.5'},
    {'nome': 'x', 'tipo': 'AAAA', 'valor': '::1'},                  # tipo nao autorizado
    {'nome': '@', 'tipo': 'CNAME', 'valor': 'site'},
    {'nome': 'x', 'tipo': 'TXT', 'valor': 'aspas " nao'},
    {'nome': 'x', 'tipo': 'A', 'valor': '192.168.100.5', 'ttl': 5},
])
def test_registro_invalido(dados):
    with pytest.raises(config.ErroValidacao):
        config.validar_registro(dados)


def test_regras_do_conjunto():
    base = semente()
    with pytest.raises(config.ErroValidacao):   # duplicado
        config.validar_conjunto(base + [config.validar_registro({'nome': 'site', 'tipo': 'A', 'valor': '192.168.100.10'})])
    with pytest.raises(config.ErroValidacao):   # CNAME nao exclusivo
        config.validar_conjunto(base + [config.validar_registro({'nome': 'www', 'tipo': 'TXT', 'valor': 'oi'})])
    with pytest.raises(config.ErroValidacao):   # MX para nome sem A
        config.validar_conjunto(base + [config.validar_registro({'nome': '@', 'tipo': 'MX', 'valor': 'www', 'prioridade': 20})])
    with pytest.raises(config.ErroValidacao):   # dois PTR para o mesmo IP
        config.validar_conjunto(base + [config.validar_registro({'nome': 'outro', 'tipo': 'A', 'valor': '192.168.100.10', 'ptr': True})])
    with pytest.raises(config.ErroValidacao):   # CNAME para nome inexistente
        config.validar_conjunto(base + [config.validar_registro({'nome': 'x', 'tipo': 'CNAME', 'valor': 'nada'})])


def test_serial_nunca_volta():
    hoje = date(2026, 12, 2)
    assert config.proximo_serial(None, hoje) == 2026120200
    assert config.proximo_serial(2026120200, hoje) == 2026120201
    assert config.proximo_serial(2026120399, hoje) == 2026120400   # restauracao: serial novo, maior


def test_politica_recusa_diretivas_e_tipos():
    script = carregar_script('console-dns')
    assert script.politica('$INCLUDE /etc/shadow\n', 'empresa.test')
    assert script.politica('x IN AAAA ::1\n', 'empresa.test')
    assert script.politica('$GENERATE 1-10 h$ A 1.1.1.$\n', 'empresa.test')


def test_api_dns_permissoes_e_versao(cliente, app):
    assert cliente('leitor').post('/api/dns/inicializar', {'chave': str(uuid.uuid4())}).status_code == 403
    cl = cliente('admin')
    r = cl.post('/api/dns/inicializar', {'chave': str(uuid.uuid4())})
    assert r.status_code == 202, r.get_json()
    con = db.abrir(app.config['DB_PATH'])
    v = con.execute('SELECT * FROM dns_versao').fetchone()
    assert v['situacao'] == 'pendente' and str(v['serial']).startswith(date.today().strftime('%Y%m%d'))
    assert con.execute('SELECT COUNT(*) FROM dns_registro').fetchone()[0] == 0   # so muda apos o worker confirmar
    r = cl.post('/api/dns/registros', {'nome': 'teste', 'tipo': 'A', 'valor': '192.168.100.50', 'chave': str(uuid.uuid4())})
    assert r.status_code == 409   # tarefa de DNS ainda aberta
    assert cl.post('/api/dns/consultar', {'nome': '-x; rm', 'tipo': 'A'}).status_code == 400
    assert cl.get('/dns').status_code == 200
