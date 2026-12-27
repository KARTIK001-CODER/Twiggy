import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import check_db_connection, get_db
from app.models import (
    Address,
    Cart,
    CartItem,
    Conversation,
    ConversationMessage,
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    Restaurant,
    User,
    UserProfile,
)


def test_database_connectivity(db_session: Session) -> None:
    ok, err = check_db_connection(db_session)
    assert ok is True
    assert err is None
    assert db_session.execute(text("SELECT 1")).scalar_one() == 1


def test_get_db_session_cleanup(monkeypatch, test_engine) -> None:
    from sqlalchemy.orm import sessionmaker
    import app.db.session as session_mod

    SessionLocal = sessionmaker(bind=test_engine, autocommit=False, autoflush=False)
    monkeypatch.setattr(session_mod, "get_session_factory", lambda: SessionLocal)

    gen = get_db()
    session = next(gen)
    assert session.is_active
    gen.close()


def test_model_relationships_and_ownership(db_session: Session) -> None:
    user = User(
        email=f"user_{uuid.uuid4()}@example.com",
        password_hash="hashed",
        full_name="Test User",
    )
    profile = UserProfile(user=user, diet_preference="veg", allergens=["peanut"], default_city="Bengaluru")
    address = Address(
        user=user,
        label="Home",
        address_line="12 MG Road",
        city="Bengaluru",
        lat=12.9716,
        lng=77.5946,
        is_default=True,
    )
    restaurant = Restaurant(
        id="RTST01",
        name="Test Kitchen",
        city="Bengaluru",
        cuisine="South Indian",
        description="Test description",
        lat=12.97,
        lng=77.59,
        rating=4.5,
        open_hours="10:00-23:00",
        is_open=True,
        price_band=2,
    )
    dish = Dish(
        id="DTST01",
        restaurant=restaurant,
        name="Masala Dosa",
        veg_type="veg",
        jain_friendly=False,
        spice_level=2,
        allergens=[],
        price=150,
        prep_minutes=15,
        rating=4.6,
    )
    cart = Cart(user=user, restaurant=restaurant)
    cart_item = CartItem(cart=cart, dish=dish, quantity=2)
    order = Order(
        user=user,
        restaurant=restaurant,
        address=address,
        status="PENDING_CONFIRMATION",
        subtotal_inr=300,
        delivery_fee_inr=30,
        tax_inr=15,
        total_inr=345,
        estimated_eta_minutes=25,
    )
    order_item = OrderItem(
        order=order,
        dish=dish,
        dish_name_snapshot="Masala Dosa",
        unit_price_inr=150,
        quantity=2,
        line_total_inr=300,
    )
    confirmation = OrderConfirmation(
        order=order,
        user=user,
        token_hash="sha256-hash",
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
    )
    conv = Conversation(user=user, title="Lunch")
    msg = ConversationMessage(conversation=conv, role="user", content="Find veg dosa")

    db_session.add_all([user, profile, address, restaurant, dish, cart, cart_item, order, order_item, confirmation, conv, msg])
    db_session.commit()

    assert user.profile.diet_preference == "veg"
    assert user.cart.items[0].dish.id == "DTST01"
    assert order.confirmation.user_id == user.id
    assert conv.messages[0].content == "Find veg dosa"


def test_foreign_key_constraints_enforced(db_session: Session) -> None:
    orphan_dish = Dish(
        id="DTST99",
        restaurant_id="NONEXISTENT_R",
        name="Orphan Dish",
        veg_type="veg",
        jain_friendly=True,
        spice_level=1,
        allergens=[],
        price=100,
        prep_minutes=10,
        rating=4.0,
    )
    db_session.add(orphan_dish)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()
