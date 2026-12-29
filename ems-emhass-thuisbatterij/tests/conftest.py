"""Gedeelde opbouw voor de EMS-tests.

Elke test start een echte (lege) Home Assistant in het geheugen en laadt daar de
EMS-packages uit ../packages in. Er is geen echte batterij: de opdrachten aan de
Anker (select.select_option en number.set_value) worden opgevangen, zodat de test
kan controleren WAT er naar de batterij gestuurd zou worden.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util.yaml import Secrets, load_yaml
from pytest_homeassistant_custom_component.common import (
    async_fire_time_changed,
    async_mock_service,
)

PACKAGES = Path(__file__).resolve().parent.parent / "packages"
TZ = ZoneInfo("Europe/Amsterdam")

# Entiteiten van de Anker SOLIX-integratie (zie ems_uitvoer.yaml)
ANKER_MODUS = (
    "select.anker_solix_solarbank_max_ac_bedrijfsmodus_apparaat_werkt_in_externe_modus"
)
ANKER_RICHTING = "select.anker_solix_solarbank_max_ac_netvermogen"
ANKER_VERMOGEN = "number.anker_solix_solarbank_max_ac_vermogensbesturing"

# Instellingen zoals op een gewoon dashboard (helpers hebben geen beginwaarde in de packages)
INSTELLINGEN = {
    "input_number.ems_soc_min": 15,
    "input_number.ems_soc_max": 100,
    "input_number.ems_max_laden": 3500,
    "input_number.ems_max_ontladen": 3500,
    "input_number.ems_netsetpunt": 20,
    "input_number.ems_batt_kwh": 7,
    "input_number.ems_rendement": 85,
    "input_number.ems_goedkoop_uren": 4,
    "input_number.ems_duur_uren": 4,
    "input_number.ems_marge": 0.05,
    "input_number.ems_periodes_per_uur": 1,
    "input_number.ems_stap_w": 50,
}
EMHASS_INSTELLINGEN = {
    "input_number.ems_emhass_drempel": 100,
}


def lokale_tijd(dag: int, uur: int, minuut: int = 0, seconde: int = 0) -> datetime:
    """Een tijdstip in december 2026, Nederlandse tijd."""
    return datetime(2026, 12, dag, uur, minuut, seconde, tzinfo=TZ)


class NepGeheimen(Secrets):
    """Elke !secret wordt "dummy": de tests praten niet met EMHASS of EnergyZero."""

    def get(self, requester_path: str, secret: str) -> str:
        return "dummy"


def laad_package(naam: str) -> dict:
    """Lees een package-bestand in."""
    return load_yaml(PACKAGES / f"{naam}.yaml", NepGeheimen(PACKAGES)) or {}


class Batterij:
    """Vangt alle opdrachten aan de (nep-)batterij op."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.select_calls = async_mock_service(hass, "select", "select_option")
        self.number_calls = async_mock_service(hass, "number", "set_value")

    @property
    def vermogens(self) -> list[float]:
        """Alle waarden die naar de vermogensbesturing van de Anker zijn gestuurd."""
        return [
            float(c.data["value"])
            for c in self.number_calls
            if ANKER_VERMOGEN in _ids(c)
        ]

    @property
    def richtingen(self) -> list[str]:
        return [
            c.data["option"] for c in self.select_calls if ANKER_RICHTING in _ids(c)
        ]

    @property
    def modi(self) -> list[str]:
        return [c.data["option"] for c in self.select_calls if ANKER_MODUS in _ids(c)]

    def wis(self) -> None:
        self.select_calls.clear()
        self.number_calls.clear()


def _ids(call) -> list[str]:
    ids = call.data.get("entity_id", [])
    return [ids] if isinstance(ids, str) else list(ids)


async def tijd_vooruit(hass: HomeAssistant, freezer, seconden: float) -> None:
    """Laat de klok verder lopen, zodat tijd-triggers en wachttijden afgaan."""
    freezer.tick(timedelta(seconds=seconden))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


@pytest.fixture
def auto_enable_custom_integrations():
    """Niet nodig: we gebruiken alleen standaard-integraties."""


@pytest.fixture
async def ems(hass: HomeAssistant):
    """Start Home Assistant met de EMS-packages. Geef een functie terug om te laden."""
    await hass.config.async_set_time_zone("Europe/Amsterdam")

    async def laden(
        *,
        brein: bool = True,
        emhass: bool = False,
        automations: tuple[str, ...] = (),
        extra_sensoren: tuple[str, ...] = (),
        ophaal_sensoren: tuple[str, ...] = (),
    ) -> Batterij:
        helpers = laad_package("ems_helpers")
        uitvoer = laad_package("ems_uitvoer")
        config: dict = {k: dict(v) for k, v in helpers.items()}
        templates: list = []
        alle_automations = list(uitvoer.get("automation", []))

        if brein:
            templates += laad_package("ems_brein")["template"]
        if emhass:
            em = laad_package("ems_emhass")
            for domein in (
                "input_boolean",
                "input_number",
                "input_select",
                "input_text",
            ):
                config.setdefault(domein, {}).update(em.get(domein, {}))
            # Alleen het stukje dat het plan leest ("EMS EMHASS plan nu"); het ophalen van prijzen en
            # het aanroepen van EMHASS zelf (internet) laten we weg.
            for blok in em["template"]:
                sensoren = [
                    s
                    for s in blok.get("sensor", [])
                    if s.get("unique_id") in ("ems_emhass_plan_nu", *extra_sensoren)
                ]
                if sensoren and "trigger" not in blok and "triggers" not in blok:
                    templates.append({"sensor": sensoren})
                # Sensoren die zelf iets ophalen (jeroen.nl): het hele blok, met een nep-antwoord uit de test
                elif any(
                    s.get("unique_id") in ophaal_sensoren
                    for s in blok.get("sensor", [])
                ):
                    templates.append(blok)
            alle_automations += em.get("automation", [])

        config["template"] = templates
        config["script"] = uitvoer["script"]
        config["automation"] = [a for a in alle_automations if a["id"] in automations]

        batterij = Batterij(hass)
        async_mock_service(hass, "notify", "mobile_app_jouw_telefoon")

        for domein in (
            "input_boolean",
            "input_select",
            "input_number",
            "input_datetime",
            "input_text",
        ):
            if domein in config:
                assert await async_setup_component(
                    hass, domein, {domein: config[domein]}
                )
        assert await async_setup_component(hass, "homeassistant", {})
        assert await async_setup_component(hass, "persistent_notification", {})
        assert await async_setup_component(
            hass, "template", {"template": config["template"]}
        )
        assert await async_setup_component(hass, "script", {"script": config["script"]})
        assert await async_setup_component(
            hass, "automation", {"automation": config["automation"]}
        )
        await hass.async_block_till_done()

        waarden = dict(INSTELLINGEN)
        if emhass:
            waarden.update(EMHASS_INSTELLINGEN)
        for entiteit, waarde in waarden.items():
            await hass.services.async_call(
                "input_number",
                "set_value",
                {"entity_id": entiteit, "value": waarde},
                blocking=True,
            )
        await hass.services.async_call(
            "input_boolean",
            "turn_on",
            {"entity_id": "input_boolean.ems_prijsbewust"},
            blocking=True,
        )
        # De Anker staat al in externe modus en heeft nog geen richting
        hass.states.async_set(ANKER_MODUS, "third_party_control")
        hass.states.async_set(ANKER_RICHTING, "standby")
        hass.states.async_set(ANKER_VERMOGEN, "0", {"min": 0, "max": 3500})
        await hass.async_block_till_done()
        return batterij

    return laden


async def zet(hass: HomeAssistant, waarden: dict[str, object]) -> None:
    """Zet meetwaarden (sensoren) en wacht tot alle berekeningen bijgewerkt zijn."""
    for entiteit, waarde in waarden.items():
        if isinstance(waarde, tuple):
            hass.states.async_set(entiteit, str(waarde[0]), waarde[1])
        else:
            hass.states.async_set(entiteit, str(waarde))
    await hass.async_block_till_done()
    await herbereken(hass)


async def herbereken(hass: HomeAssistant) -> None:
    """Laat alle EMS-berekeningen opnieuw rekenen, in volgorde (sommige gebruiken elkaars uitkomst).

    In een echt huis veranderen metingen elke paar seconden en gebeurt dit vanzelf.
    In een test zetten we alle waarden in een keer, dus helpen we HA even.
    """
    volgorde = [
        "sensor.ems_spread",
        "sensor.ems_doel_soc_net",
        "sensor.ems_gewenste_modus",
        "sensor.ems_gewenst_vermogen",
        "sensor.ems_emhass_plan_nu",
        "sensor.ems_fase_l1_laadruimte",
    ]
    bestaand = [e for e in volgorde if hass.states.get(e) is not None]
    for entiteit in bestaand:
        await hass.services.async_call(
            "homeassistant", "update_entity", {"entity_id": entiteit}, blocking=True
        )
    await hass.async_block_till_done()


async def schakel(hass: HomeAssistant, entiteit: str, aan: bool) -> None:
    await hass.services.async_call(
        "input_boolean",
        "turn_on" if aan else "turn_off",
        {"entity_id": entiteit},
        blocking=True,
    )
    await hass.async_block_till_done()


async def kies_modus(hass: HomeAssistant, modus: str) -> None:
    await hass.services.async_call(
        "input_select",
        "select_option",
        {"entity_id": "input_select.ems_modus", "option": modus},
        blocking=True,
    )
    await hass.async_block_till_done()
