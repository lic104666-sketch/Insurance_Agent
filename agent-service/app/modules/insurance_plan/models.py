from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger, String, Text, Numeric, Integer,
    ForeignKey, CheckConstraint, UniqueConstraint, Index, text
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column

# 根据你项目中的实际位置调整导入路径
from app.common.models import Base, CreateAtMixin, UpdateAtMixin


class InsurancePlan(Base, CreateAtMixin, UpdateAtMixin):
    """用户保存的保险产品组合方案"""

    __tablename__ = "insurance_plans"

    __table_args__ = (
        CheckConstraint(
            "annual_premium_budget >= 0",
            name="chk_insurance_plans_budget"
        ),
        CheckConstraint(
            "status IN ('uninsured', 'applying', 'insured')",
            name="chk_insurance_plans_status"
        ),
        Index("idx_insurance_plans_user", "user_id", "status"),
        {"comment": "用户保存的保险产品组合方案"}
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        comment="方案主键"
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id"),
        nullable=False,
        comment="方案所属用户"
    )

    plan_name: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        comment="方案名称"
    )

    summary: Mapped[str | None] = mapped_column(
        Text,
        comment="方案整体说明"
    )

    insured_profile: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=dict,
        server_default=text("'{}'::jsonb"),
        nullable=False,
        comment="推荐时使用的被保险人画像"
    )

    annual_premium_budget: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2),
        comment="组合年缴预算参考"
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="uninsured",
        server_default="uninsured",
        nullable=False,
        comment="方案投保状态"
    )


class InsurancePlanItem(Base, CreateAtMixin, UpdateAtMixin):
    """保险组合方案中的产品项"""

    __tablename__ = "insurance_plan_items"

    __table_args__ = (
        CheckConstraint(
            "priority >= 1",
            name="insurance_plan_items_priority_check"
        ),
        CheckConstraint(
            "annual_premium_budget >= 0",
            name="chk_insurance_plan_items_budget"
        ),
        CheckConstraint(
            "status IN ('uninsured', 'insured')",
            name="chk_insurance_plan_items_status"
        ),
        UniqueConstraint(
            "plan_id", "product_id",
            name="uk_insurance_plan_items_plan_product"
        ),
        Index("idx_insurance_plan_items_plan", "plan_id", "status"),
        {"comment": "保险组合方案中的产品项"}
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        comment="方案项主键"
    )

    plan_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("insurance_plans.id", ondelete="CASCADE"),
        nullable=False,
        comment="所属保险方案"
    )

    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id"),
        nullable=False,
        comment="推荐产品"
    )

    priority: Mapped[int] = mapped_column(
        Integer,
        default=1,
        server_default=text("1"),
        nullable=False,
        comment="方案内展示顺序"
    )

    recommendation_reason: Mapped[str | None] = mapped_column(
        Text,
        comment="推荐该产品的理由"
    )

    annual_premium_budget: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2),
        comment="产品年缴预算参考"
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="uninsured",
        server_default="uninsured",
        nullable=False,
        comment="方案项投保状态"
    )



class User(Base, CreateAtMixin, UpdateAtMixin):
    """保险商城用户账户"""

    __tablename__ = "users"

    __table_args__ = {"comment": "保险商城用户账户"}

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
        comment="用户主键"
    )

    username: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
        unique=True,
        comment="登录用户名"
    )

    email: Mapped[str] = mapped_column(
        String(160),
        nullable=False,
        unique=True,
        comment="用户邮箱"
    )

    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="哈希处理后的登录密码"
    )

    display_name: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        comment="用户展示名称"
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="active",
        server_default="active",
        nullable=False,
        comment="账户状态"
    )