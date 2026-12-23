from app import memory


def test_lessons_are_saved_and_found():
    assert memory.recall("anything") == []
    memory.remember("1", "An online shop with a cart. Problem fixed: totals ignored discounts.")
    memory.remember("2", "A hospital appointment calendar. Problem fixed: time zones.")
    assert "shop" in memory.recall("e-commerce store checkout", count=1)[0]
