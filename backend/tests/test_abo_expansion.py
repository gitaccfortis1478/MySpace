from formaos.catalogue.curate_abo_subset import infer_category
from formaos.definitions import CATEGORIES


def test_abo_product_classes():
    examples = {
        "MATTRESS": "mattress", "FAUCET": "faucet",
        "REFRIGERATOR": "refrigerator", "MICROWAVE_OVEN": "microwave",
        "AIR_CONDITIONER": "air_conditioner", "ELECTRIC_FAN": "fan",
        "TOILET": "toilet", "SINK": "basin", "BATHROOM_VANITY": "vanity",
        "TOWEL_HOLDER": "towel_rack", "SHOWERHEAD": "shower", "SAUTE_FRY_PAN": "utensil",
    }
    for label, expected in examples.items():
        assert expected in CATEGORIES
        assert infer_category({"product_type": label}) == expected


def test_room_specific_products():
    assert infer_category({"product_type": "PLUMBING_FIXTURE", "item_name": "Bathroom sink faucet"}) == "faucet"
    assert infer_category({"product_type": "HOME_BED_AND_BATH", "item_name": "Foam mattress"}) == "mattress"


def test_accessories_do_not_become_appliances_or_fixtures():
    for label, title in [
        ("SHOWERHEAD", "Floor drain strainer"),
        ("AIR_CONDITIONER", "Square air conditioner cover"),
        ("REFRIGERATOR", "Thermoelectric car cooler"),
        ("FAUCET", "Kitchen faucet"),
        ("FAUCET", "Grifo de cocina"),
        ("PLUMBING_FIXTURE", "Bathroom sink faucet replacement cartridge"),
        ("HOME", "Waterproof mattress pad"),
        ("TOILET_SEAT", "Soft close toilet seat"),
    ]:
        assert infer_category({"product_type": label, "item_name": title}) is None
