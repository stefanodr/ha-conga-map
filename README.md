# Conga Map

[Italiano](README.it.md)

Shows the saved map of a Tuya based Cecotec Conga vacuum in Home Assistant: rooms, walls, dock and cleaning path. Tested with the file of one Conga 8290 Immortal. It runs alongside `tuya_local` and the Tuya integration, and only sends read requests.

## Installation
1. In HACS, search for **Conga Map** and download it. *(Available only once the integration is listed in HACS.)*
2. Alternative, custom repository: HACS > Custom repositories > `https://github.com/stefanodr/ha-conga-map`, type **Integration**.
3. Manual: copy `custom_components/conga_map` into `/config/custom_components/`.

Restart Home Assistant, then add **Conga Map** from Settings > Devices & services.

## Requirements
A cloud project on the Tuya developer platform with the app account that shows the map linked to it, and the **IoT Core**, **Authorization Token Management** and **Sweeping Robot Open Service** APIs. You need Access ID, Access Secret, Device ID and data center.

## Entity
`camera.conga_map`, with attributes `cleaning_start`, `cleaning_duration_min`, `cleaned_area_m2`, `rooms`, `map_downloaded`, `last_update_ok`.

```yaml
type: picture-entity
entity: camera.conga_map
show_name: false
show_state: false
```

Room names and path visibility: integration options (**Configure**).

## Limitations
- It shows the **newest saved map**, not the live position.
- Checked every 10 minutes. To check now, run `homeassistant.update_entity` on the camera.
- If the Tuya IoT Core subscription expires, the map stops updating. The last picture stays until Home Assistant restarts.
- No room or zone cleaning.
