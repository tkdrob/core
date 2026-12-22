# Router features missing from Home Assistant

Need white logo

Features which would be useful, but which no router integration in core offers. This was
checked on 2026-12-22 by searching the code of the 55 other integrations in the category
`computers_network.routers_network` at commit `454105a479c`. The search used keywords, so an
integration which names a feature unusually could have been missed.

"Source" is where DD-WRT provides the data. Endpoints were read from the firmware source
code and have not been tried on a router.

## Worth building first

### 1. Wi-Fi channel congestion

- **Use:** Notice that a neighbor's network slows down yours, and see at what time of day.
- **Entities:** Sensor for channel use in percent, sensor for the noise floor per radio.
- **Source:** `wl_busy`, `wl_active` and `wl_quality` in `Status_Wireless.live.asp`.
- **Obstacle:** These fields describe the radio which was last selected in the web
  interface. Reading another one changes that selection for everybody
  (`wifiselect.cgi`). This needs a change in DD-WRT, such as a parameter for the
  interface.
- **Also possible for:** UniFi and Omada, if their APIs provide channel use.

### 2. Event for failed logins to the router

- **Use:** Get a notification when somebody tries to guess the router password.
- **Entities:** Event entity with the address of the client.
- **Source:** DD-WRT logs `httpd login failure for <address>`, which `syslog.cgi?<offset>`
  returns 50 lines at a time. The system log has to be enabled.
- **Obstacle:** Lines need to be remembered between polls to not report them twice.

### 3. Event for a changed public IP address

- **Use:** Update a firewall rule, a VPN peer or a DNS record. A trigger on the existing
  IP address sensor also fires when the router becomes unavailable and returns.
- **Entities:** Event entity with the old and the new address.
- **Source:** `wan_ipaddr`, which the DD-WRT integration already reads.
- **Better place:** A shared helper or trigger, since most router integrations have a
  sensor for the address.

### 4. Dynamic DNS status

- **Use:** Find out that remote access is broken before you need it.
- **Entities:** Binary sensor with the device class `problem`.
- **Source:** `ddns_status` in `DDNS.live.asp`.
- **Obstacle:** DD-WRT returns the log of the update client as text, which differs per
  provider. Comparing the public IP address with a DNS lookup is more reliable.

## Useful for some

### 5. VPN tunnels of the router

- **Use:** Notice a broken tunnel between two sites, or see who is connected.
- **Entities:** Connectivity binary sensor and traffic sensors per tunnel or peer.
- **Source:** `Status_OpenVPN.asp`. The traffic of `tun` and `oet` interfaces is already
  available as interface sensors.
- **Obstacle:** The page contains the output of shell scripts and has no stable format.

### 6. Unexpected restarts

- **Use:** Tell a crash from a restart which was requested, to find a failing power
  supply or bad firmware.
- **Entities:** Event entity with the types `requested` and `unexpected`.
- **Source:** A falling uptime without a press of the restart button. `crashlog.cgi` can
  add the reason.

### 7. Use of the DHCP address pool

- **Use:** Get a warning before new devices can not join the network anymore.
- **Entities:** Sensor for the used addresses in percent.
- **Source:** `dhcp_num` and `dhcp_leases` in `Status_Lan.live.asp`.

### 8. Port forwards which were opened with UPnP

- **Use:** Notice that a device opened a port to the internet.
- **Entities:** Event entity for a new port forward. The `upnp` integration only counts
  them, and `fritz` only controls the ones which were created by the user.
- **Source:** `upnp_forwards` in `UPnP.live.asp`.

### 9. Active connections per client

- **Use:** Find a device with malware or a stuck download.
- **Entities:** Sensor per client, disabled by default.
- **Source:** The fourth item of every record in `arp_table`, which is already requested.
- **Note:** With this change `ddwrt` is the first integration with a sensor for the
  connections of the whole router.

## The DD-WRT integration compared with UniFi

UniFi Network is the only UniFi integration with entities like these. UniFi AP only tracks
clients, and UniFi Access, Protect and Discovery do not cover Wi-Fi or routing. Nothing
here has been tried on a router.

| Feature | UniFi Network | DD-WRT |
| --- | --- | --- |
| SSID | Every network is a device with its SSID as name | Added: sensors of wireless interfaces are named after their SSID |
| Access rules | Switch per firewall policy and traffic rule | Added: switch per access rule with a name |
| Channel | No entities | Added: sensor per radio. It is unknown for a radio which selects its own channel, unless it is the one which is selected in the web interface |
| Transmit power | No entities | Possible: the configured value is on `Wireless_Basic.asp` |
| Port forwards | Switch per port forward | Risky: `validate_forward_spec` rebuilds the whole list from the form, so every entry has to be sent again and a missing one is deleted |
| Wi-Fi networks | Switch per network | Risky: `save_prefix` skips missing fields, but sets the netmask of every wireless interface to zero if it is missing. The previous network mode also has to be remembered to turn a radio on again |
| Blocking a client | Switch per selected client | Only an access rule, or a MAC filter for wireless clients. Both are lists which are saved as a whole |

## Left out of the DD-WRT integration on purpose

| Feature | Reason |
| --- | --- |
| Running shell commands | `Diagnostics.asp` allows it, but it would give every user of Home Assistant full control of the router. |
| Firmware updates | There is no feed of releases, and beta builds are not suitable for every router. |
| Traffic totals of DD-WRT (`ttraff`) | They have a resolution of 1 MiB and need an option to be enabled. The interface counters have neither problem. |
| Discovery | No announcement which identifies DD-WRT reliably was found. |
