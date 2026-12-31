from fastapi import Query
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Annotated
from app.infra.database import get_session
from app.modules.product.models import Product
from app.modules.product.schemas import ProductResponse
from app.modules.product.service import ProductService

router = APIRouter(prefix="/api/v1/products", tags=["products"])


async def get_product_service(
        session: AsyncSession = Depends(get_session), ) -> ProductService:
    return ProductService(session)


@router.get("", response_model=list[ProductResponse])
async def list_products(
        category: str | None = None,
        service: ProductService = Depends(get_product_service),
) -> list[Product]:
    return await service.list_products(category)


@router.get("/candidates",response_model=list[ProductResponse])
async def list_productsSpecific(
        ategories: list[str] = Query(...),
        premium_min: float = 2000,
        limit_per_category: int = 5,
        service: ProductService = Depends(get_product_service)
) -> list[ProductResponse]:
    print(ategories)
    print(premium_min)
    print(limit_per_category)

    return await service.list_productsSpecific(ategories,premium_min,limit_per_category)


