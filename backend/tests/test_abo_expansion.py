from formaos.catalogue.curate_abo_subset import infer_category
from formaos.definitions import CATEGORIES


def test_abo_product_classes():
    examples = {
        "REFRIGERATOR": "refrigerator", "MICROWAVE_OVEN": "microwave",
        "AIR_CONDITIONER": "air_conditioner", "ELECTRIC_FAN": "fan",
        "TOILET": "toilet", "SINK": "basin", "BATHROOM_VANITY": "vanity",
        "TOWEL_HOLDER": "towel_rack", "SHOWERHEAD": "shower", "SAUTE_FRY_PAN": "utensil",
    }
    for label, expected in examples.items():
        assert expected in CATEGORIES
        assert infer_category({"product_type": label}) == expected


def test_accessories_do_not_become_appliances_or_fixtures():
    for label, title in [
        ("SHOWERHEAD", "Floor drain strainer"),
        ("AIR_CONDITIONER", "Square air conditioner cover"),
        ("REFRIGERATOR", "Thermoelectric car cooler"),
        ("PLUMBING_FIXTURE", "Bathroom sink faucet"),
        ("TOILET_SEAT", "Soft close toilet seat"),
    ]:
        assert infer_category({"product_type": label, "item_name": title}) is None
