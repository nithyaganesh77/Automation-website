from typing import List, Optional
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.database.session import get_db
from app.models.all_models import InventoryItem
from app.schemas.gimbooks import (
    InventoryItemCreate,
    InventoryItemUpdate,
    InventoryItemOut,
    StockAdjustRequest,
)
from app.api.deps import AuthenticatedContext, get_current_user_context
from app.services.audit_service import AuditService

router = APIRouter(prefix="/inventory", tags=["Stock & Inventory"])


@router.get("", response_model=List[InventoryItemOut])
def list_inventory_items(
    search: Optional[str] = Query(None),
    low_stock_only: bool = Query(False),
    item_type: Optional[str] = Query(None),
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    query = db.query(InventoryItem).filter(
        InventoryItem.organization_id == auth_ctx.organization_id
    )
    if search:
        pattern = f"%{search}%"
        query = query.filter(
            (InventoryItem.name.ilike(pattern))
            | (InventoryItem.hsn_sac.ilike(pattern))
            | (InventoryItem.sku.ilike(pattern))
        )
    if item_type:
        query = query.filter(InventoryItem.item_type == item_type)
    if low_stock_only:
        query = query.filter(
            InventoryItem.item_type == "GOODS",
            InventoryItem.current_stock <= InventoryItem.low_stock_threshold,
        )

    return query.order_by(desc(InventoryItem.updated_at)).all()


@router.post("", response_model=InventoryItemOut)
def create_inventory_item(
    req: InventoryItemCreate,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    item = InventoryItem(
        organization_id=auth_ctx.organization_id,
        **req.model_dump()
    )
    db.add(item)
    db.commit()
    db.refresh(item)

    AuditService.log_event(
        db=db,
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        action="INVENTORY_ITEM_CREATED",
        entity_type="INVENTORY",
        entity_id=item.id,
        details={"name": item.name, "hsn_sac": item.hsn_sac, "stock": str(item.current_stock)},
    )
    return item


@router.patch("/{item_id}", response_model=InventoryItemOut)
def update_inventory_item(
    item_id: str,
    req: InventoryItemUpdate,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    item = db.query(InventoryItem).filter(
        InventoryItem.id == item_id,
        InventoryItem.organization_id == auth_ctx.organization_id,
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Product or service not found.")

    for field, val in req.model_dump(exclude_unset=True).items():
        if val is not None:
            setattr(item, field, val)

    db.commit()
    db.refresh(item)
    return item


@router.post("/{item_id}/adjust-stock", response_model=InventoryItemOut)
def adjust_stock(
    item_id: str,
    req: StockAdjustRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    item = db.query(InventoryItem).filter(
        InventoryItem.id == item_id,
        InventoryItem.organization_id == auth_ctx.organization_id,
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Product not found.")

    new_stock = item.current_stock + req.adjustment
    if new_stock < Decimal("0.000"):
        new_stock = Decimal("0.000")
    item.current_stock = new_stock
    db.commit()
    db.refresh(item)

    AuditService.log_event(
        db=db,
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        action="STOCK_ADJUSTED",
        entity_type="INVENTORY",
        entity_id=item.id,
        details={"adjustment": str(req.adjustment), "new_stock": str(new_stock), "reason": req.reason},
    )
    return item


@router.delete("/{item_id}")
def delete_inventory_item(
    item_id: str,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    item = db.query(InventoryItem).filter(
        InventoryItem.id == item_id,
        InventoryItem.organization_id == auth_ctx.organization_id,
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Product or service not found.")
    db.delete(item)
    db.commit()
    return {"status": "deleted", "id": item_id}
