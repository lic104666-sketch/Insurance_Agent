from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func
from app.modules.product.models import Product


class ProductRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    #1\
    async def find_by_category(self, category: str | None = None, ) -> list[Product]:
        # 1.组装查询条件
        # 1.1.默认只查询active状态的产品
        conditions = [Product.status == "active"]
        # 1.2.如果有category，则添加category过滤
        if category:
            conditions.append(Product.category == category)
        # 2.查询产品列表
        products = await self.session.scalars(
            select(Product)
            .where(*conditions)
            .order_by(Product.id.asc())
        )
        return products.all()


    #2\
    async def find_by_specific(self,
                               categories: list[str],
                               premium_min: float,
                               limit_per_category: int) -> Product:
        # 1. 按保险类别分组，并对组内产品进行编号
        #language=file-reference
        #diagram = "docs/subquery.png"  图解位置
        conditions = [
            Product.category.in_(categories),
            Product.status == "active"
        ]

        if premium_min is not None:
            conditions.append(Product.min_premium <= premium_min)

        subquery = (
            select(
                Product.id,
                func.row_number().over(
                    partition_by=Product.category,
                    order_by=Product.id
                ).label("rn")
            )
            .where(
                *conditions
            )
            .subquery()
        )

        # 2.MCP 查询每个类别中指定数量的产品
        stmt = (
            select(Product)
            .join(subquery, Product.id == subquery.c.id)
            .where(subquery.c.rn <= limit_per_category)
            .order_by(Product.category, subquery.c.rn)
        )

        # 3. 执行查询
        result = await self.session.execute(stmt)

        return list(result.scalars().all())