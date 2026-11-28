import re

from odoo import models

BUDGET_REQUEST_CHANNEL = re.compile(r"^vpk_budget_request_(\d+)$")


class IrWebsocket(models.AbstractModel):
    _inherit = "ir.websocket"

    def _build_bus_channel_list(self, channels):
        channels = list(channels)
        request_ids = []
        for channel in list(channels):
            match = isinstance(channel, str) and BUDGET_REQUEST_CHANNEL.match(channel)
            if match:
                channels.remove(channel)
                request_ids.append(int(match.group(1)))
        if request_ids and self.env.user and self.env.user._is_internal():
            requests = self.env["departmental.budget.request"].search(
                [("id", "in", request_ids)]
            )
            channels.extend((request, "state") for request in requests)
        return super()._build_bus_channel_list(channels)
