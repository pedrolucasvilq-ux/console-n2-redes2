class ErroOperacao(Exception):
    """Falha confirmada de uma tarefa (o efeito NAO ocorreu ou foi revertido)."""

    def __init__(self, mensagem, resultado=None):
        super().__init__(mensagem)
        self.resultado = resultado
