"""Tests voor de EMHASS-sturing (ems_emhass.yaml, automation "EMHASS: batterij sturen").

EMHASS zelf (de optimalisatie) draait hier niet: de test zet een kant-en-klaar plan klaar,
precies zoals EMHASS dat in sensor.p_batt_forecast publiceert. Daarna kijken we wat
Home Assistant met dat plan doet: welke opdracht gaat er naar de batterij?
"""

import pytest
from conftest import ANKER_VERMOGEN, lokale_tijd, schakel, tijd_vooruit, zet

AUTOMATIONS = (
    "ems_emhass_stuur",
    "ems_emhass_onderhoud",
    "ems_emhass_plan_oud",
    "ems_emhass_uit",
)


async def publiceer_plan(hass, *watt):
    """Zet een EMHASS-plan klaar: per uur het gewenste vermogen (+ ontladen, - laden)."""
    plan = [{"date": f"uur {i}", "p_batt_forecast": str(w)} for i, w in enumerate(watt)]
    await zet(
        hass, {"sensor.p_batt_forecast": (watt[0], {"battery_scheduled_power": plan})}
    )


async def huis(hass, *, soc=50, net=500, batterij=0):
    await zet(
        hass,
        {
            "sensor.ems_batterij_soc": soc,
            "sensor.ems_net_vermogen": net,
            "sensor.ems_batterij_vermogen": batterij,
        },
    )


@pytest.fixture
async def emhass(hass, ems, freezer):
    """EMHASS stuurt, het regels-brein staat uit. Het is 04:00 's nachts."""
    freezer.move_to(lokale_tijd(19, 4))
    batterij = await ems(brein=False, emhass=True, automations=AUTOMATIONS)
    await schakel(hass, "input_boolean.ems_emhass_actief", True)
    return batterij


async def test_plan_laden_wordt_uitgevoerd(hass, emhass, freezer):
    await publiceer_plan(hass, -2000, 0, 0)
    await huis(hass, soc=30)
    await tijd_vooruit(hass, freezer, 15)
    assert emhass.richtingen == ["charge"]
    assert emhass.vermogens == [2000]


async def test_plan_ontladen_dekt_alleen_het_huis(hass, emhass, freezer):
    """Ontladen volgt het huisverbruik (geen teruglevering), tenzij terugleveren aan staat."""
    await publiceer_plan(hass, 2500)
    await huis(hass, soc=80, net=1220, batterij=0)
    await tijd_vooruit(hass, freezer, 15)
    assert emhass.richtingen == ["discharge"]
    assert emhass.vermogens == [1200]


async def test_dure_piek_met_terugleveren_volgt_het_plan(hass, emhass, freezer):
    await schakel(hass, "input_boolean.ems_emhass_terugleveren", True)
    await publiceer_plan(hass, 2500)
    await huis(hass, soc=80, net=300)
    await tijd_vooruit(hass, freezer, 15)
    assert emhass.vermogens == [2500]


async def test_volle_batterij_laadt_niet(hass, emhass, freezer):
    await publiceer_plan(hass, -2000)
    await huis(hass, soc=100)
    await tijd_vooruit(hass, freezer, 15)
    assert all(v == 0 for v in emhass.vermogens)
    assert "charge" not in emhass.richtingen


async def test_lege_batterij_ontlaadt_niet(hass, emhass, freezer):
    await publiceer_plan(hass, 2000)
    await huis(hass, soc=15, net=1500)
    await tijd_vooruit(hass, freezer, 15)
    assert "discharge" not in emhass.richtingen
    assert all(v == 0 for v in emhass.vermogens)


async def test_bijna_lege_batterij_laadt_direct_bij(hass, emhass, freezer):
    """Onder 12% gaat onderhoudsladen aan; onder 8% laadt hij direct met 1500 W, wat het plan ook zegt."""
    await publiceer_plan(hass, 0)
    await huis(hass, soc=20)
    await huis(hass, soc=7)  # 's nachts leeggelopen
    assert hass.states.get("input_boolean.ems_emhass_onderhoud").state == "on"
    await tijd_vooruit(hass, freezer, 15)
    assert emhass.richtingen == ["charge"]
    assert emhass.vermogens == [1500]

    # Vanaf 18% stopt onderhoudsladen weer
    await huis(hass, soc=18)
    assert hass.states.get("input_boolean.ems_emhass_onderhoud").state == "off"


async def test_laden_binnen_de_grens_van_de_anker(hass, emhass, freezer):
    """Bij lage SOC laat de Anker maar ~2400 W laden toe. Een hogere opdracht weigert hij.

    Echt gebeurd op 13-12-2026: 716 foutmeldingen en een uur niet geladen. Nu wordt elke opdracht begrensd
    op wat de Anker op dat moment toelaat (met 50 W marge), afgerond op stappen van 50 W.
    """
    hass.states.async_set(
        ANKER_VERMOGEN, "0", {"max_charge_power": 2398, "max_discharge_power": 3500}
    )
    await publiceer_plan(hass, -3500)
    await huis(hass, soc=10)
    await tijd_vooruit(hass, freezer, 15)
    assert emhass.vermogens == [2300]


async def test_laden_corrigeert_voor_het_deel_van_het_uur_dat_over_is(
    hass, emhass, freezer
):
    """EMHASS rekent elk kwartier alsof er nog een heel uur over is. Om :15 is er nog 45 minuten:
    een plan van 750 W wordt dan 1000 W, zodat het uur toch de geplande hoeveelheid laadt."""
    freezer.move_to(lokale_tijd(19, 4, 15))
    await publiceer_plan(hass, -750, 0)
    await huis(hass, soc=30)
    await tijd_vooruit(hass, freezer, 15)
    assert emhass.vermogens == [1000]


async def test_droogloop_stuurt_niets(hass, emhass, freezer):
    await schakel(hass, "input_boolean.ems_droogloop", True)
    await publiceer_plan(hass, -2000)
    await huis(hass, soc=30)
    await tijd_vooruit(hass, freezer, 15)
    assert emhass.vermogens == []


async def test_plan_ouder_dan_30_minuten_wordt_niet_meer_gevolgd(hass, emhass, freezer):
    await publiceer_plan(hass, -2000, -2000)
    await huis(hass, soc=30)
    await tijd_vooruit(hass, freezer, 15)
    assert emhass.vermogens == [2000]
    emhass.wis()

    # EMHASS valt stil: geen nieuw plan. Na 30 minuten stopt de sturing.
    await tijd_vooruit(hass, freezer, 31 * 60)
    await huis(hass, soc=40, net=200, batterij=-2000)
    await tijd_vooruit(hass, freezer, 15)
    assert emhass.vermogens == []


async def test_plan_ouder_dan_40_minuten_zet_batterij_in_rust(hass, emhass, freezer):
    """De veiligheid: 40 minuten geen vers plan = batterij op 0 W en EMHASS uit, met een melding."""
    await tijd_vooruit(hass, freezer, 25 * 60)  # EMHASS staat al even aan
    await publiceer_plan(hass, -2000, -2000)
    await huis(hass, soc=30)
    emhass.wis()

    for _ in range(45):  # 45 minuten, minuut voor minuut
        await tijd_vooruit(hass, freezer, 60)

    assert hass.states.get("input_boolean.ems_emhass_actief").state == "off"
    assert emhass.vermogens[-1] == 0
