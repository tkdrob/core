"""Switches for the DD-WRT integration."""

from typing import Any, override

from aioddwrt import AccessRule

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, PlatformNotReady
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import DdWrtAccessRuleCoordinator, DdWrtConfigEntry

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DdWrtConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switches."""
    coordinator = DdWrtAccessRuleCoordinator(hass, entry.runtime_data)
    await coordinator.async_refresh()
    if not coordinator.last_update_success:
        raise PlatformNotReady(
            translation_domain=DOMAIN, translation_key="cannot_connect"
        )
    async_add_entities(
        DdWrtAccessRuleSwitch(coordinator, rule) for rule in coordinator.data.values()
    )


class DdWrtAccessRuleSwitch(
    CoordinatorEntity[DdWrtAccessRuleCoordinator], SwitchEntity
):
    """Switch which enables a rule of the access restrictions."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False
    _attr_has_entity_name = True
    _attr_translation_key = "access_rule"

    def __init__(
        self, coordinator: DdWrtAccessRuleCoordinator, rule: AccessRule
    ) -> None:
        """Initialize the switch."""
        super().__init__(coordinator)
        mac = coordinator.router.data.info.mac
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, mac)})
        self._attr_translation_placeholders = {"rule": rule.name}
        self._attr_unique_id = f"{mac}_access_rule_{rule.rule_id}"
        self._name = rule.name
        self._rule_id = rule.rule_id

    @property
    def _rule(self) -> AccessRule | None:
        """Return the rule, unless another one took its place."""
        rule = self.coordinator.data.get(self._rule_id)
        return rule if rule and rule.name == self._name else None

    @property
    @override
    def available(self) -> bool:
        """Return whether the rule still exists."""
        return super().available and self._rule is not None

    @property
    @override
    def is_on(self) -> bool | None:
        """Return whether the rule is enabled."""
        return self._rule.enabled if self._rule else None

    async def _async_set_enabled(self, enabled: bool) -> None:
        """Enable or disable the rule."""
        coordinator = self.coordinator
        try:
            rule = await coordinator.router.async_send_command(
                coordinator.router.client.set_access_rule(
                    AccessRule(
                        enabled=not enabled, name=self._name, rule_id=self._rule_id
                    ),
                    enabled=enabled,
                )
            )
        except HomeAssistantError:
            await coordinator.async_request_refresh()
            raise
        coordinator.async_set_updated_data(coordinator.data | {self._rule_id: rule})

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable the rule."""
        await self._async_set_enabled(True)

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable the rule."""
        await self._async_set_enabled(False)
