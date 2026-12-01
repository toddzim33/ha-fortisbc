"""DataUpdateCoordinator for FortisBC."""
from __future__ import annotations

import logging
import time
from datetime import timedelta

from fortisbc import FortisbcClient
from fortisbc import FortisbcAuthError, FortisbcError

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_PASSWORD, CONF_USERNAME, DOMAIN, UPDATE_INTERVAL_HOURS

_LOGGER = logging.getLogger(__name__)


class FortisbcCoordinator(DataUpdateCoordinator):
    """Manages polling FortisBC and distributing data to sensors."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(hours=UPDATE_INTERVAL_HOURS),
        )
        self._username = entry.data[CONF_USERNAME]
        self._password = entry.data[CONF_PASSWORD]

    async def _async_update_data(self) -> dict:
        """Fetch data from FortisBC portal.

        The portal's JSF navigation occasionally lands on an unexpected
        interstitial page (session/timing flakiness on FortisBC's end, not
        a credentials or code problem — confirmed by re-running the same
        flow moments apart with mixed success). A fresh client/session is
        retried a few times before giving up, since a clean session usually
        gets through even when the previous attempt didn't.
        """
        def _fetch() -> dict:
            last_err: FortisbcError | None = None
            for attempt in range(3):
                client = FortisbcClient(self._username, self._password)
                try:
                    client.login()
                    return client.fetch_all()
                except FortisbcAuthError:
                    raise
                except FortisbcError as err:
                    last_err = err
                    _LOGGER.warning(
                        "FortisBC fetch attempt %d/3 failed (%s) — retrying with a fresh session",
                        attempt + 1,
                        err,
                    )
                    if attempt < 2:
                        time.sleep(5)
                finally:
                    client.close()
            raise last_err

        try:
            return await self.hass.async_add_executor_job(_fetch)
        except FortisbcAuthError as err:
            raise ConfigEntryAuthFailed(err) from err
        except FortisbcError as err:
            raise UpdateFailed(f"FortisBC fetch failed: {err}") from err
