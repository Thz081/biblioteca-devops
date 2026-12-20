from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Optional
from datetime import date
import logging
import os
import requests

app = FastAPI(title="Microsservico de Emprestimos", version="1.1.0")

BOOKS_SERVICE_URL = os.getenv("BOOKS_SERVICE_URL", "http://books-service:8001")

class Loan(BaseModel):
    id: int
    book_id: int
    usuario: str
    data_emprestimo: str
    data_devolucao: Optional[str] = None
    ativo: bool = True

class LoanCreate(BaseModel):
    id: int
    book_id: int
    usuario: str

fake_db_loans = []

@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "loans-service"}

@app.get("/loans", response_model=List[Loan])
def consultar_emprestimos():
    return fake_db_loans

@app.get("/loans/active", response_model=List[Loan])
def verificar_emprestimos_ativos():
    return [l for l in fake_db_loans if l["ativo"]]

DEMO = os.getenv("LOANS_DEMO") == "1"
logger = logging.getLogger(__name__)


def consultar_disponibilidade(book_id: int):
    try:
        resp = requests.get(f"{BOOKS_SERVICE_URL}/books/{book_id}", timeout=5)
        if resp.status_code == 404:
            raise HTTPException(404, "Livro não encontrado")
        if resp.status_code != 200:
            raise HTTPException(503, "Catálogo indisponível")
        disponivel = resp.json()["disponivel"]
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(503, "Não foi possível consultar o catálogo") from exc
    if disponivel is False:
        raise HTTPException(400, "Livro já emprestado")
    if disponivel is not True:
        raise HTTPException(503, "Disponibilidade desconhecida")


def atualizar_catalogo(loan_id: int, book_id: int, disponivel: bool):
    try:
        resp = requests.put(
            f"{BOOKS_SERVICE_URL}/books/{book_id}",
            json={"disponivel": disponivel},
            timeout=5,
        )
        if resp.status_code == 200 and resp.json()["disponivel"] is disponivel:
            return
    except (requests.RequestException, ValueError, KeyError, TypeError):
        logger.warning("Falha de comunicação durante a atualização do catálogo")
    logger.error("Conferir catálogo: empréstimo=%s livro=%s disponível=%s",
                 loan_id, book_id, disponivel)
    raise HTTPException(503, "Atualização não confirmada. Confira o catálogo antes de repetir.")


@app.post("/loans", response_model=Loan, status_code=201)
def registrar_emprestimo(loan_in: LoanCreate):
    if not DEMO:
        consultar_disponibilidade(loan_in.book_id)
        atualizar_catalogo(loan_in.id, loan_in.book_id, False)

    new_loan = {
        "id": loan_in.id,
        "book_id": loan_in.book_id,
        "usuario": loan_in.usuario,
        "data_emprestimo": str(date.today()),
        "data_devolucao": None,
        "ativo": True
    }
    fake_db_loans.append(new_loan)
    return new_loan

@app.post("/loans/{loan_id}/return", response_model=Loan)
def registrar_devolucao(loan_id: int):
    for idx, loan in enumerate(fake_db_loans):
        if loan["id"] == loan_id:
            if not loan["ativo"]:
                raise HTTPException(status_code=400, detail="Emprestimo ja foi devolvido")
            
            if not DEMO:
                atualizar_catalogo(loan_id, loan["book_id"], True)

            loan["ativo"] = False
            loan["data_devolucao"] = str(date.today())
            fake_db_loans[idx] = loan
            return loan
            
    raise HTTPException(status_code=404, detail="Emprestimo nao encontrado")
