import unittest
from unittest.mock import patch

from fastapi import HTTPException
from app.loans import main as loans


class Emprestimos(unittest.TestCase):
    def setUp(self):
        loans.fake_db_loans.clear()
        self.addCleanup(loans.fake_db_loans.clear)
        self.enterContext(patch.object(loans, "DEMO", False))
        self.get = self.enterContext(patch.object(loans.requests, "get"))
        self.put = self.enterContext(patch.object(loans.requests, "put"))
        self.get.return_value.status_code = self.put.return_value.status_code = 200
        self.get.return_value.json.return_value = {"disponivel": True}
        self.put.return_value.json.return_value = {"disponivel": False}
        self.dados = loans.LoanCreate(id=1, book_id=2, usuario="Leitor fictício")

    def conferir_recusa(self, status):
        with self.assertRaises(HTTPException) as erro:
            loans.registrar_emprestimo(self.dados)
        self.assertEqual(erro.exception.status_code, status)
        self.assertEqual(loans.consultar_emprestimos(), [])

    def test_consulta_sem_resposta(self):
        self.get.side_effect = loans.requests.Timeout()
        self.conferir_recusa(503)
        self.put.assert_not_called()

    def test_livro_indisponivel(self):
        self.get.return_value.json.return_value = {"disponivel": False}
        self.conferir_recusa(400)
        self.put.assert_not_called()

    def test_atualizacao_incerta(self):
        self.put.side_effect = loans.requests.Timeout()
        with self.assertLogs(loans.logger, level="ERROR") as log:
            self.conferir_recusa(503)
        self.assertIn("livro=2", log.output[0])

    def test_devolucao_so_apos_confirmacao(self):
        loans.registrar_emprestimo(self.dados)
        self.put.return_value.status_code = 500
        with self.assertLogs(loans.logger), self.assertRaises(HTTPException) as erro:
            loans.registrar_devolucao(1)
        self.assertEqual(erro.exception.status_code, 503)
        self.assertEqual(len(loans.verificar_emprestimos_ativos()), 1)
        self.put.return_value.status_code = 200
        self.put.return_value.json.return_value = {"disponivel": True}
        loans.registrar_devolucao(1)
        self.assertEqual(loans.verificar_emprestimos_ativos(), [])

    def test_demonstracao_explicita(self):
        with patch.object(loans, "DEMO", True):
            loans.registrar_emprestimo(self.dados)
            loans.registrar_devolucao(1)
        self.get.assert_not_called()
        self.put.assert_not_called()
