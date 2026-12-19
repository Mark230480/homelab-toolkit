"""Tests voor het uitvoerende deel (ems_uitvoer.yaml): wat gaat er echt naar de batterij?

Er is geen echte batterij aangesloten. De test vangt de opdrachten op die Home Assistant
naar de Anker zou sturen (richting: charge/discharge, en het aantal Watt).
"""

import asyncio

import pytest
from conftest import (
    ANKER_MODUS,
    ANKER_RICHTING,
    kies_modus,
    lokale_tijd,
    schakel,
    tijd_vooruit,
    zet,
)


async def zet_batterij(hass, vermogen):
    await hass.services.async_call(
        "script", "ems_batterij_zet", {"vermogen": vermogen}, blocking=True
    )
    await hass.async_block_till_done()


@pytest.fixture(autouse=True)
def ochtend(freezer):
    freezer.move_to(lokale_tijd(19, 10))


# ---------- Het script "EMS batterij zetten" ----------


async def test_ontladen(hass, ems):
    batterij = await ems()
    await zet_batterij(hass, 1200)
    assert batterij.richtingen == ["discharge"]
    assert batterij.vermogens == [1200]


async def test_laden(hass, ems):
    batterij = await ems()
    await zet_batterij(hass, -800)
    assert batterij.richtingen == ["charge"]
    # De Anker wil een positief getal; de richting staat in de aparte keuze "charge"
    assert batterij.vermogens == [800]


async def test_standby(hass, ems):
    batterij = await ems()
    await zet_batterij(hass, 0)
    assert batterij.richtingen == []
    assert batterij.vermogens == [0]


async def test_nooit_meer_dan_3500_watt(hass, ems):
    batterij = await ems()
    await zet_batterij(hass, 9000)
    await zet_batterij(hass, -9000)
    assert batterij.vermogens == [3500, 3500]


async def test_richting_niet_opnieuw_sturen_als_hij_al_goed_staat(hass, ems):
    batterij = await ems()
    hass.states.async_set(ANKER_RICHTING, "discharge")
    await zet_batterij(hass, 500)
    assert batterij.richtingen == []
    assert batterij.vermogens == [500]


async def test_batterij_eerst_in_externe_modus(hass, ems, freezer):
    """Staat de Anker nog in zijn eigen app-modus, dan eerst omzetten naar externe besturing."""
    batterij = await ems()
    hass.states.async_set(ANKER_MODUS, "self_consumption")
    await hass.services.async_call(
        "script", "ems_batterij_zet", {"vermogen": 700}, blocking=False
    )
    for _ in range(20):  # het script even laten starten (niet wachten tot het klaar is)
        await asyncio.sleep(0)
    assert batterij.modi == ["third_party_control"]
    assert (
        batterij.vermogens == []
    )  # het script wacht 2 seconden tot de Anker is omgeschakeld

    await tijd_vooruit(hass, freezer, 3)
    assert batterij.vermogens == [700]


# ---------- De hele keten: prijs -> modus -> regelaar -> batterij ----------


AUTOMATIONS = ("ems_modus_overnemen", "ems_regelaar")


async def dure_piek(hass):
    await zet(
        hass,
        {
            "sensor.ems_prijs_inkoop": 0.45,
            "sensor.ems_prijs_max_vandaag": 0.45,
            "sensor.ems_prijs_rang": 24,
            "sensor.ems_batterij_soc": 80,
            "sensor.ems_pv_forecast_rest_vandaag": 0,
            "sensor.ems_verbruik_verwacht_per_dag": 10,
            "sensor.ems_net_vermogen": 1020,
            "sensor.ems_batterij_vermogen": 0,
        },
    )


async def test_keten_dure_piek_stuurt_batterij_aan(hass, ems, freezer):
    batterij = await ems(automations=AUTOMATIONS)
    await schakel(hass, "input_boolean.ems_actief", True)
    await dure_piek(hass)

    await tijd_vooruit(hass, freezer, 300)  # de modus wordt elke 5 minuten overgenomen
    assert hass.states.get("input_select.ems_modus").state == "Ontladen duur"
    await tijd_vooruit(hass, freezer, 10)  # de regelaar draait elke 10 seconden
    assert batterij.richtingen == ["discharge"]
    assert batterij.vermogens[-1] == 1000


async def test_droogloop_stuurt_niets(hass, ems, freezer):
    """Droogloop = alles rekenen, niets sturen. Handig om het EMS eerst te bekijken."""
    batterij = await ems(automations=AUTOMATIONS)
    await schakel(hass, "input_boolean.ems_actief", True)
    await schakel(hass, "input_boolean.ems_droogloop", True)
    await dure_piek(hass)

    await tijd_vooruit(hass, freezer, 300)
    await tijd_vooruit(hass, freezer, 10)
    # Het brein rekent wel ...
    assert hass.states.get("input_select.ems_modus").state == "Ontladen duur"
    assert float(hass.states.get("sensor.ems_gewenst_vermogen").state) == 1000
    # ... maar de batterij krijgt geen opdracht
    assert batterij.vermogens == []
    assert batterij.richtingen == []


async def test_ems_uit_stuurt_niets(hass, ems, freezer):
    batterij = await ems(automations=AUTOMATIONS)
    await kies_modus(hass, "Ontladen duur")
    await dure_piek(hass)
    await tijd_vooruit(hass, freezer, 10)
    assert batterij.vermogens == []


async def test_regelaar_stuurt_niet_bij_elke_kleine_schommeling(hass, ems, freezer):
    """Kleine schommelingen geven geen nieuwe opdracht (spaart de batterij en de Wi-Fi)."""
    batterij = await ems(automations=AUTOMATIONS)
    await schakel(hass, "input_boolean.ems_actief", True)
    await dure_piek(hass)
    await tijd_vooruit(hass, freezer, 300)
    await tijd_vooruit(hass, freezer, 10)
    assert batterij.vermogens[-1] == 1000
    batterij.wis()

    # De batterij levert nu 1000 W; het huis trekt 30 W meer uit het net (1030 W, afgerond op 50 W = nog steeds 1000 W)
    await zet(
        hass, {"sensor.ems_batterij_vermogen": 1000, "sensor.ems_net_vermogen": 50}
    )
    await tijd_vooruit(hass, freezer, 10)
    assert batterij.vermogens == []

    # Trekt het huis 300 W extra, dan wel bijsturen
    await zet(hass, {"sensor.ems_net_vermogen": 320})
    await tijd_vooruit(hass, freezer, 10)
    assert batterij.vermogens == [1300]
