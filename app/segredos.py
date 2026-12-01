"""Cifra de segredos em transito na fila (ex.: senha de usuario Samba). A chave fica em arquivo separado do banco."""
from cryptography.fernet import Fernet
from flask import current_app


def _fernet():
    with open(current_app.config['CHAVE_SEGREDOS'], 'rb') as f:
        return Fernet(f.read().strip())


def cifrar(texto):
    return _fernet().encrypt(texto.encode('utf-8'))


def decifrar(dados):
    return _fernet().decrypt(dados).decode('utf-8')
