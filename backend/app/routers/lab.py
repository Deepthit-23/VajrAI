"""
POST /api/v1/simulate, /terrain, /attack, GET /lab-input/{id}     Owner: Team Lead

Try ideas on the real models without saving anything (see ml/lab.py).
"""

from fastapi import APIRouter, HTTPException

from backend.app import database
from backend.app.schemas import AttackIn, LabInput
from ml import lab

router = APIRouter()


@router.post("/simulate")
def simulate(x: LabInput):
    """Score an imagined payment and find what would flip the decision."""
    return lab.simulate(x.model_dump())


@router.post("/terrain")
def terrain(x: LabInput):
    """Risk for every hour and 26 amounts, with the other inputs fixed."""
    return lab.terrain(x.model_dump())


@router.get("/lab-input/{transaction_id}", response_model=LabInput)
def lab_input(transaction_id: str):
    """The /simulate input that reproduces a saved transaction."""
    saved = database.get_transaction(transaction_id)
    if saved is None:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return lab.input_from_transaction(saved["raw"], saved["graph_score"])


@router.post("/attack")
def attack(x: AttackIn):
    """Score a series of payments made with one stolen card."""
    return lab.run_attack(x.start_hour, [p.model_dump() for p in x.payments])
