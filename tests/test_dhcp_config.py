"""Validacao de reservas DHCP, configuracao gerada e politica do script privilegiado."""
import json
import uuid

import pytest

from app import db
from app.dhcp import config
from conftest import carregar_script

UBUNTU = {'mac': '08-00-27-2D-DD-FB', 'ip': '192.168.100.20', 'hostname': 'ubuntu', 'descricao': 'VM cliente'}


def test_conf_gerada_passa_na_politica_e_nao_anuncia_gateway():
    r = config.validar_reserva(UBUNTU)
    assert r['mac'] == '08:00:27:2d:dd:fb'
    texto = config.gerar_conf([r])
    conf = json.loads(texto)['Dhcp4']
    assert conf['interfaces-config'] == {'interfaces': ['enp0s8']}
    assert conf['subnet4'][0]['pools'] == [{'pool': '192.168.100.100 - 192.168.100.150'}]
    assert {'name': 'domain-name-servers', 'data': '192.168.100.10'} in conf['option-data']
    assert not any(o['name'] == 'routers' for o in conf['option-data'])
    assert carregar_script('console-dhcp').politica(json.loads(texto)) == []


@pytest.mark.parametrize('campo,valor', [
    ('mac', 'zz:00:27:2d:dd:fb'), ('mac', '01:00:5e:00:00:01'), ('mac', 'ff:ff:ff:ff:ff:ff'),
    ('ip', '192.168.100.120'),      # dentro da faixa dinamica
    ('ip', '192.168.100.10'),       # infraestrutura
    ('ip', '10.0.2.15'), ('ip', '192.168.100.255'), ('hostname', 'nome com espaco'),
])
def test_reserva_invalida(campo, valor):
    with pytest.raises(config.ErroValidacao):
        config.validar_reserva({**UBUNTU, campo: valor})


def test_duplicidades():
    a = config.validar_reserva(UBUNTU)
    with pytest.raises(config.ErroValidacao):
        config.validar_conjunto([a, config.validar_reserva({**UBUNTU, 'ip': '192.168.100.21'})])   # mesmo MAC
    with pytest.raises(config.ErroValidacao):
        config.validar_conjunto([a, config.validar_reserva({**UBUNTU, 'mac': '08:00:27:00:00:01'})])  # mesmo IP


@pytest.mark.parametrize('alteracao', [
    lambda d: d['interfaces-config'].update({'interfaces': ['enp0s3']}),          # NAT
    lambda d: d['interfaces-config'].update({'interfaces': ['*']}),
    lambda d: d['option-data'].append({'name': 'routers', 'data': '192.168.100.10'}),
    lambda d: d['subnet4'][0].update({'pools': [{'pool': '192.168.100.2 - 192.168.100.254'}]}),
    lambda d: d.update({'hooks-libraries': [{'library': '/tmp/x.so'}]}),
])
def test_politica_recusa(alteracao):
    conf = json.loads(config.gerar_conf([config.validar_reserva(UBUNTU)]))
    alteracao(conf['Dhcp4'])
    assert carregar_script('console-dhcp').politica(conf)


def test_api_ativacao_exige_confirmacao_e_reserva_exige_ativacao(cliente, app):
    cl = cliente('admin')
    assert cl.post('/api/dhcp/reservas', {**UBUNTU, 'chave': str(uuid.uuid4())}).status_code == 409
    assert cl.post('/api/dhcp/ativar', {'chave': str(uuid.uuid4())}).status_code == 400
    r = cl.post('/api/dhcp/ativar', {'sem_outro_dhcp': True, 'chave': str(uuid.uuid4())})
    assert r.status_code == 202, r.get_json()
    con = db.abrir(app.config['DB_PATH'])
    assert con.execute('SELECT situacao FROM dhcp_versao').fetchone()[0] == 'pendente'
    assert cliente('operador').post('/api/dhcp/reservas', {**UBUNTU, 'chave': str(uuid.uuid4())}).status_code == 403
    assert cl.get('/dhcp').status_code == 200
    assert cliente('leitor').get('/api/dhcp/estado').status_code == 200
