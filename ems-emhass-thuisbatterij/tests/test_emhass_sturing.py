"""Tests voor de EMHASS-sturing (ems_emhass.yaml, automation "EMHASS: batterij sturen").

EMHASS zelf (de optimalisatie) draait hier niet: de test zet een kant-en-klaar plan klaar,
precies zoals EMHASS dat in sensor.p_batt_forecast publiceert. Daarna kijken we wat
Home Assistant met dat plan doet: welke opdracht gaat er naar de batterij?
"""

from datetime import datetime, timedelta

import pytest
from conftest import (
    ANKER_VERMOGEN,
    TZ,
    herbereken,
    lokale_tijd,
    schakel,
    tijd_vooruit,
    zet,
)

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


# ---------- v2.8: laadvloer ----------


async def zet_laadvloer(hass, watt):
    await hass.services.async_call(
        "input_number",
        "set_value",
        {"entity_id": "input_number.ems_laadvloer", "value": watt},
        blocking=True,
    )


async def test_klein_laadplan_laadt_op_de_laadvloer(hass, emhass, freezer):
    """EMHASS plant 200 W laden. Dat is weinig rendement (~79%), dus laden we op de laadvloer van 500 W."""
    await zet_laadvloer(hass, 500)
    await publiceer_plan(hass, -200, 0)
    await huis(hass, soc=30)
    await tijd_vooruit(hass, freezer, 15)
    assert emhass.richtingen == ["charge"]
    assert emhass.vermogens == [500]


async def test_zonder_laadvloer_volgt_het_kleine_plan(hass, emhass, freezer):
    await publiceer_plan(hass, -200, 0)
    await huis(hass, soc=30)
    await tijd_vooruit(hass, freezer, 15)
    assert emhass.vermogens == [200]


async def test_weinig_zonoverschot_onder_de_laadvloer_laadt_niet(hass, emhass, freezer):
    await zet_laadvloer(hass, 500)
    await schakel(hass, "input_boolean.ems_emhass_volg_zon", True)
    await publiceer_plan(hass, 0)
    await huis(hass, soc=50, net=-300)
    await tijd_vooruit(hass, freezer, 15)
    assert "charge" not in emhass.richtingen


async def test_zonoverschot_laden_met_laadvloer_en_marge(hass, emhass, freezer):
    """Start boven 500 W overschot, blijft laden tot het overschot onder 400 W zakt."""
    await zet_laadvloer(hass, 500)
    await schakel(hass, "input_boolean.ems_emhass_volg_zon", True)
    await publiceer_plan(hass, 0)
    await huis(hass, soc=50, net=-700)
    await tijd_vooruit(hass, freezer, 15)
    assert emhass.richtingen == ["charge"]
    assert emhass.vermogens == [700]

    # Het overschot zakt naar 450 W (de batterij laadt nog 700 W): blijven laden
    await huis(hass, soc=50, net=250, batterij=-700)
    await tijd_vooruit(hass, freezer, 15)
    assert emhass.vermogens[-1] == 450

    # Onder 400 W overschot: stoppen
    await huis(hass, soc=50, net=100, batterij=-450)
    await tijd_vooruit(hass, freezer, 15)
    assert emhass.vermogens[-1] == 0


# ---------- v2.8: planningshorizon 24 of 48 uur ----------


@pytest.fixture
async def invoer(hass, ems, freezer):
    """Alleen de invoersensor voor EMHASS. Het is 19-12 08:00: de prijzen van morgen zijn er nog niet."""
    freezer.move_to(lokale_tijd(19, 8))
    await ems(brein=False, emhass=True, extra_sensoren=("ems_emhass_invoer",))
    vandaag = lokale_tijd(19, 0)
    # Bekende beursprijzen: gisteren en vandaag, 10 ct + 1 ct per uur
    uren = [
        [
            int((vandaag + timedelta(hours=h)).timestamp()),
            round(0.10 + (h % 24) / 100, 4),
        ]
        for h in range(-24, 24)
    ]

    def zon(dag):
        return {
            "detailedHourly": [
                {
                    "period_start": (
                        lokale_tijd(dag, 0) + timedelta(hours=h)
                    ).isoformat(),
                    "pv_estimate": 1.0 if 10 <= h <= 14 else 0.0,
                }
                for h in range(24)
            ]
        }

    await zet(
        hass,
        {
            "sensor.ems_prijzen_markt": (48, {"uren": uren}),
            "sensor.solcast_pv_forecast_voorspelling_vandaag": (5, zon(19)),
            "sensor.solcast_pv_forecast_voorspelling_morgen": (5, zon(20)),
        },
    )


async def zet_horizon(hass, uren):
    await hass.services.async_call(
        "input_number",
        "set_value",
        {"entity_id": "input_number.ems_emhass_horizon", "value": uren},
        blocking=True,
    )
    await hass.services.async_call(
        "homeassistant",
        "update_entity",
        {"entity_id": "sensor.ems_emhass_invoer"},
        blocking=True,
    )
    await hass.async_block_till_done()


async def test_standaard_plant_24_uur(hass, invoer):
    st = hass.states.get("sensor.ems_emhass_invoer")
    assert st.state == "24"
    for lijst in ("prijs_in", "prijs_uit", "pv", "load"):
        assert len(st.attributes[lijst]) == 24


async def test_48_uur_vult_onbekende_prijzen_en_zon_aan(hass, invoer):
    """Om 08:00 zijn alleen de prijzen tot vanavond bekend. De rest komt van dezelfde uren eerder."""
    await zet_horizon(hass, 48)
    st = hass.states.get("sensor.ems_emhass_invoer")
    assert st.state == "48"
    for lijst in ("prijs_in", "prijs_uit", "pv", "load"):
        assert len(st.attributes[lijst]) == 48
    prijs = st.attributes["prijs_in"]
    # 08:00 vandaag, 08:00 morgen (= gisteren-plus-een-dag) en 08:00 overmorgen geven dezelfde beursprijs
    assert prijs[0] == prijs[24]
    assert st.attributes["morgen_geschat"] is True
    # Zon: 12:00 vandaag is punt 4, 12:00 morgen punt 28. Overmorgen (punt 48+) valt buiten 48 uur.
    # Na middernacht overmorgen herhaalt Solcast morgen (dag 3 staat standaard uit).
    pv = st.attributes["pv"]
    assert pv[4] > 0 and pv[4] == pv[28] and pv[0] == 0


# ---------- v2.8 (homelab): op het hele uur max 90 s wachten op nieuw uurplan ----------


async def test_wacht_op_het_hele_uur_op_nieuw_plan(hass, emhass, freezer):
    """Op het hele uur wacht de sturing max 90 s tot het nieuwe uurplan binnen is."""
    freezer.move_to(lokale_tijd(19, 4, 45))
    await publiceer_plan(hass, -1000, -2000)
    await huis(hass, soc=30)
    emhass.wis()

    # Het wordt 05:00:15 — het plan komt nog van 04:45, dus even wachten
    freezer.move_to(lokale_tijd(19, 5, 0, 0))
    await herbereken(hass)
    await tijd_vooruit(hass, freezer, 15)
    assert emhass.vermogens == []

    # Om 05:00:30 komt het nieuwe uurplan binnen: direct uitvoeren
    freezer.move_to(lokale_tijd(19, 5, 0, 30))
    await publiceer_plan(hass, -2500, 0)
    await tijd_vooruit(hass, freezer, 15)
    assert emhass.richtingen == ["charge"]
    assert emhass.vermogens == [2500]


async def test_na_90_seconden_verder_met_oud_plan(hass, emhass, freezer):
    """Komt er geen nieuw uurplan binnen, dan gaat de sturing na 90 s verder met het oude plan."""
    freezer.move_to(lokale_tijd(19, 4, 45))
    await publiceer_plan(hass, -1000, -2000)
    await huis(hass, soc=30)
    emhass.wis()

    freezer.move_to(lokale_tijd(19, 5, 0, 0))
    await herbereken(hass)
    await tijd_vooruit(hass, freezer, 15)
    assert emhass.vermogens == []

    # Na 90 s (05:01:45) wordt het oude plan voor uur 1 (-2000 W) alsnog gevolgd
    freezer.move_to(lokale_tijd(19, 5, 1, 30))
    await tijd_vooruit(hass, freezer, 15)
    assert emhass.richtingen == ["charge"]
    assert emhass.vermogens == [2000]


# ---------- v2.9 (homelab): onderhoudsladen voorrang in goedkoopste uur ----------


async def test_onderhoudsladen_niet_geblokkeerd_door_klein_plan_of_prijsslot(
    hass, emhass, freezer
):
    """Onder 18% in het goedkoopste uur laadt de batterij minimaal 1500 W, ook als EMHASS een klein
    laadblok plant terwijl het prijsslot (ems_laden_prijs_ok) uit staat."""
    nu = lokale_tijd(19, 4)
    # 04:00 is het goedkoopste uur van de komende 12 uur
    uren = [
        [int((nu + timedelta(hours=h)).timestamp()), 0.05 if h == 0 else 0.25]
        for h in range(12)
    ]
    await zet(
        hass,
        {
            "sensor.ems_prijzen_markt": (12, {"uren": uren}),
            "binary_sensor.ems_laden_prijs_ok": "off",
        },
    )
    await publiceer_plan(hass, -400, 0)
    await huis(hass, soc=20)
    await huis(hass, soc=11)  # onder 12%: onderhoudsladen aan
    assert hass.states.get("input_boolean.ems_emhass_onderhoud").state == "on"

    await tijd_vooruit(hass, freezer, 15)
    assert emhass.richtingen == ["charge"]
    assert emhass.vermogens == [1500]


# ---------- v3.0 (homelab): fasebewaking L1 ----------


async def test_fasebewaking_begrenst_laden_op_l1(hass, emhass, freezer):
    """Limiet 22 A = 5060 W. Bij 3500 W verbruik op L1 blijft er 1560 W ruimte over -> max 1550 W laden."""
    await publiceer_plan(hass, -3500)
    await huis(hass, soc=30, net=3500, batterij=0)
    await zet(hass, {"sensor.p1_meter_power_phase_1": 3500})
    await tijd_vooruit(hass, freezer, 15)
    assert emhass.richtingen == ["charge"]
    assert emhass.vermogens == [1550]


async def test_fasebewaking_telt_eigen_laadstroom_niet_dubbel(hass, emhass, freezer):
    """Als de batterij al 1500 W laadt en P1 op L1 4500 W meet, is L1 zonder accu 3000 W -> 2060 W ruimte."""
    await publiceer_plan(hass, -3500)
    await huis(hass, soc=30, net=4500, batterij=-1500)
    await zet(hass, {"sensor.p1_meter_power_phase_1": 4500})
    await tijd_vooruit(hass, freezer, 15)
    assert emhass.richtingen == ["charge"]
    assert emhass.vermogens == [2050]


async def test_fasebewaking_begrenst_ontladen_niet(hass, emhass, freezer):
    """Ontladen verlaagt de stroom op L1 juist en wordt niet begrensd door de faselimiet."""
    await schakel(hass, "input_boolean.ems_emhass_terugleveren", True)
    await publiceer_plan(hass, 2500)
    await huis(hass, soc=80, net=4800, batterij=0)
    await zet(hass, {"sensor.p1_meter_power_phase_1": 4800})
    await tijd_vooruit(hass, freezer, 15)
    assert emhass.richtingen == ["discharge"]
    assert emhass.vermogens == [2500]


async def test_sensor_fase_l1_laadruimte(hass, ems, freezer):
    """sensor.ems_fase_l1_laadruimte toont de vrije laadruimte op L1 (en unavailable zonder P1-sensor)."""
    freezer.move_to(lokale_tijd(19, 12))
    await ems(brein=False, emhass=True, extra_sensoren=("ems_fase_l1_laadruimte",))

    # Zonder P1 L1-sensor: unavailable
    assert hass.states.get("sensor.ems_fase_l1_laadruimte").state == "unavailable"

    # Met 3500 W op L1 en batterij op 0 W: 22 * 230 - 3500 = 1560 W
    await zet(
        hass,
        {
            "sensor.p1_meter_power_phase_1": 3500,
            "sensor.ems_batterij_vermogen": 0,
        },
    )
    assert float(hass.states.get("sensor.ems_fase_l1_laadruimte").state) == 1560

    # Batterij laadt 1500 W (-1500), P1 meet 4500 W -> L1 zonder accu = 3000 W -> ruimte 2060 W
    await zet(
        hass,
        {
            "sensor.p1_meter_power_phase_1": 4500,
            "sensor.ems_batterij_vermogen": -1500,
        },
    )
    assert float(hass.states.get("sensor.ems_fase_l1_laadruimte").state) == 2060


# ---------- v3.1 (homelab): tariefvariabelen 2026 en 2027 ----------


async def test_tarieven_2026_en_2027(hass, ems, freezer):
    """Controleert dat prijs_in en prijs_uit met de tariefvariabelen de juiste bedragen berekenen."""
    # 2026: beursprijs 0,10 €/kWh
    freezer.move_to(lokale_tijd(19, 8))
    await ems(brein=False, emhass=True, extra_sensoren=("ems_emhass_invoer",))
    vandaag = lokale_tijd(19, 0)
    uren_2026 = [
        [int((vandaag + timedelta(hours=h)).timestamp()), 0.10] for h in range(48)
    ]
    zon_2026 = {
        "detailedHourly": [
            {
                "period_start": (vandaag + timedelta(hours=h)).isoformat(),
                "pv_estimate": 0.0,
            }
            for h in range(24)
        ]
    }
    await zet(
        hass,
        {
            "sensor.ems_prijzen_markt": (48, {"uren": uren_2026}),
            "sensor.solcast_pv_forecast_voorspelling_vandaag": (0, zon_2026),
            "sensor.solcast_pv_forecast_voorspelling_morgen": (0, zon_2026),
        },
    )
    await hass.services.async_call(
        "homeassistant",
        "update_entity",
        {"entity_id": "sensor.ems_emhass_invoer"},
        blocking=True,
    )
    await hass.async_block_till_done()
    st = hass.states.get("sensor.ems_emhass_invoer")
    assert st.attributes["prijs_in"][0] == round(0.10 * 1.21 + 0.11085 + 0.01989, 4)
    assert st.attributes["prijs_uit"][0] == round(0.10 - 0.01199 + 0.11085, 4)

    # 2027: geen saldering meer op prijs_uit, eigen energiebelasting 2027 op prijs_in
    dag_2027 = datetime(2027, 1, 2, 0, 0, tzinfo=TZ)
    freezer.move_to(datetime(2027, 1, 2, 8, 0, tzinfo=TZ))
    await hass.services.async_call(
        "input_number",
        "set_value",
        {"entity_id": "input_number.ems_emhass_energiebelasting_2027", "value": 0.12},
        blocking=True,
    )
    uren_2027 = [
        [int((dag_2027 + timedelta(hours=h)).timestamp()), 0.10] for h in range(48)
    ]
    await zet(hass, {"sensor.ems_prijzen_markt": (48, {"uren": uren_2027})})
    await hass.services.async_call(
        "homeassistant",
        "update_entity",
        {"entity_id": "sensor.ems_emhass_invoer"},
        blocking=True,
    )
    await hass.async_block_till_done()
    st = hass.states.get("sensor.ems_emhass_invoer")
    assert st.attributes["prijs_in"][0] == round(0.10 * 1.21 + 0.12 + 0.01936, 4)
    assert st.attributes["prijs_uit"][0] == round(0.10 - 0.01549, 4)
