"""Tests voor het regels-brein (ems_brein.yaml).

Het brein kiest een MODUS (wat wil ik nu?) en een VERMOGEN (hoeveel Watt?).
Afspraak in het hele EMS: + = ontladen (batterij levert aan huis), - = laden.

Instellingen in deze tests (zie conftest.py): SOC min 15%, max 100%,
max 3500 W laden/ontladen, de 4 goedkoopste en 4 duurste uren tellen mee.
"""

import pytest
from conftest import kies_modus, lokale_tijd, zet

MODUS = "sensor.ems_gewenste_modus"
VERMOGEN = "sensor.ems_gewenst_vermogen"


def markt(*, prijs=0.25, max_vandaag=0.40, rang=12, soc=50, zon_rest=0.0):
    """Een moment op de dag: stroomprijs, rang van dit uur (1 = goedkoopste van 24) en batterijstand."""
    return {
        "sensor.ems_prijs_inkoop": prijs,
        "sensor.ems_prijs_max_vandaag": max_vandaag,
        "sensor.ems_prijs_rang": rang,
        "sensor.ems_batterij_soc": soc,
        "sensor.ems_pv_forecast_rest_vandaag": zon_rest,
        "sensor.ems_verbruik_verwacht_per_dag": 10,
    }


def huis(*, net=0, batterij=0, soc=50):
    """Wat de P1-meter en de batterij nu meten. net + = we halen stroom uit het net."""
    return {
        "sensor.ems_net_vermogen": net,
        "sensor.ems_batterij_vermogen": batterij,
        "sensor.ems_batterij_soc": soc,
    }


@pytest.fixture(autouse=True)
def ochtend(freezer):
    """Standaard is het 's ochtends 10:00 (laden uit het net mag alleen voor 16:00)."""
    freezer.move_to(lokale_tijd(19, 10))


# ---------- 1. Negatieve prijs ----------


async def test_negatieve_prijs_laadt_op_vol_vermogen(hass, ems):
    await ems()
    await zet(hass, markt(prijs=-0.05, rang=1, soc=50))
    assert hass.states.get(MODUS).state == "Laden negatief"

    await kies_modus(hass, "Laden negatief")
    await zet(hass, huis(soc=50))
    assert float(hass.states.get(VERMOGEN).state) == -3500


async def test_negatieve_prijs_maar_batterij_vol_laadt_niet(hass, ems):
    await ems()
    await zet(hass, markt(prijs=-0.05, rang=1, soc=100))
    assert hass.states.get(MODUS).state != "Laden negatief"

    # Ook als de modus toch nog op "Laden negatief" staat: bij 100% gaat er 0 W naar de batterij
    await kies_modus(hass, "Laden negatief")
    await zet(hass, huis(soc=100))
    assert float(hass.states.get(VERMOGEN).state) == 0


# ---------- 2. Goedkoop uur: laden uit het net ----------


async def test_goedkoop_uur_met_genoeg_winst_laadt(hass, ems):
    await ems()
    # Nu 20 ct, piek vandaag 40 ct: 40 x 85% rendement - 20 = 14 ct winst per kWh
    await zet(hass, markt(prijs=0.20, max_vandaag=0.40, rang=2, soc=40))
    assert hass.states.get(MODUS).state == "Laden goedkoop"


async def test_goedkoop_uur_zonder_winst_laadt_niet(hass, ems):
    await ems()
    # Piek is maar 24 ct: 24 x 85% - 20 = 0,4 ct winst, minder dan de marge van 5 ct
    await zet(hass, markt(prijs=0.20, max_vandaag=0.24, rang=2, soc=40))
    assert hass.states.get(MODUS).state == "Zon laden"


async def test_goedkoop_uur_na_16_uur_laadt_niet(hass, ems, freezer):
    freezer.move_to(lokale_tijd(19, 17))
    await ems()
    await zet(hass, markt(prijs=0.20, max_vandaag=0.40, rang=2, soc=40))
    assert hass.states.get(MODUS).state == "Zon laden"


async def test_veel_zon_verwacht_laadt_minder_uit_het_net(hass, ems):
    await ems()
    # Nog 10 kWh zon verwacht, 6 kWh eigen verbruik: 4 kWh overschot vult de batterij al voor ~51%.
    await zet(hass, markt(prijs=0.20, max_vandaag=0.40, rang=2, soc=60, zon_rest=10))
    assert float(hass.states.get("sensor.ems_doel_soc_net").state) == 49
    assert hass.states.get(MODUS).state == "Zon laden"


# ---------- 3. Dure prijspiek: ontladen ----------


async def test_dure_piek_ontlaadt_voor_het_huis(hass, ems):
    await ems()
    await zet(hass, markt(prijs=0.45, rang=23, soc=80))
    assert hass.states.get(MODUS).state == "Ontladen duur"

    # Het huis trekt 1480 W uit het net. De batterij vult dat aan, min 20 W netsetpunt,
    # afgerond naar beneden op stappen van 50 W.
    await kies_modus(hass, "Ontladen duur")
    await zet(hass, huis(net=1500, batterij=0, soc=80))
    assert float(hass.states.get(VERMOGEN).state) == 1450


async def test_dure_piek_nooit_boven_maximum(hass, ems):
    await ems()
    await kies_modus(hass, "Ontladen duur")
    await zet(hass, huis(net=6000, batterij=0, soc=80))
    assert float(hass.states.get(VERMOGEN).state) == 3500


async def test_ontladen_levert_niet_terug_aan_het_net(hass, ems):
    """Ontladen duur volgt het huisverbruik: bij weinig verbruik gaat de batterij omlaag."""
    await ems()
    await kies_modus(hass, "Ontladen duur")
    # Batterij levert 1000 W, maar we leveren al 400 W terug: het huis vraagt maar ~580 W
    await zet(hass, huis(net=-400, batterij=1000, soc=80))
    assert float(hass.states.get(VERMOGEN).state) == 550


# ---------- 4. Lege batterij ----------


async def test_lege_batterij_ontlaadt_niet_bij_dure_piek(hass, ems):
    await ems()
    await zet(hass, markt(prijs=0.45, rang=24, soc=15))
    assert hass.states.get(MODUS).state != "Ontladen duur"

    # Ook als de modus toch nog op "Ontladen duur" staat: bij de minimale SOC 0 W
    await kies_modus(hass, "Ontladen duur")
    await zet(hass, huis(net=2000, batterij=0, soc=15))
    assert float(hass.states.get(VERMOGEN).state) == 0


# ---------- 5. Volle batterij ----------


async def test_volle_batterij_laadt_niet_met_zonoverschot(hass, ems):
    await ems()
    await kies_modus(hass, "Zon laden")
    # 2000 W zonoverschot gaat naar het net (net = -2000)
    await zet(hass, huis(net=-2000, batterij=0, soc=60))
    assert float(hass.states.get(VERMOGEN).state) == -2000
    await zet(hass, huis(net=-2000, batterij=0, soc=100))
    assert float(hass.states.get(VERMOGEN).state) == 0


async def test_zon_laden_ontlaadt_nooit(hass, ems):
    """In "Zon laden" mag de batterij alleen zon opslaan, niet het huis voeden."""
    await ems()
    await kies_modus(hass, "Zon laden")
    await zet(hass, huis(net=800, batterij=0, soc=90))
    assert float(hass.states.get(VERMOGEN).state) == 0


# ---------- 6. Prijsbewust uit ----------


async def test_prijsbewust_uit_geeft_gewoon_zelfverbruik(hass, ems):
    await ems()
    await hass.services.async_call(
        "input_boolean",
        "turn_off",
        {"entity_id": "input_boolean.ems_prijsbewust"},
        blocking=True,
    )
    await zet(hass, markt(prijs=-0.05, rang=1, soc=50))
    assert hass.states.get(MODUS).state == "Zelfverbruik"


# ---------- 7. Ontbrekende gegevens ----------


async def test_geen_meting_geen_vermogen(hass, ems):
    """Valt de P1-meter weg, dan is het vermogen 'onbekend' (en stuurt de regelaar niets)."""
    await ems()
    await kies_modus(hass, "Ontladen duur")
    await zet(hass, huis(net=1500, soc=80))
    await zet(hass, {"sensor.ems_net_vermogen": "unavailable"})
    assert hass.states.get(VERMOGEN).state == "unavailable"
