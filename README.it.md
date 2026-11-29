# Conga Map

[English](README.md)

Mostra in Home Assistant la mappa salvata di un robot Cecotec Conga basato su Tuya: stanze, muri, base e percorso di pulizia. Provata con il file di un Conga 8290 Immortal. Funziona accanto a `tuya_local` e all'integrazione Tuya e fa solo richieste di lettura.

## Installazione
1. In HACS cerca **Conga Map** e scaricala. *(Disponibile solo quando l'integrazione sarà nell'elenco HACS.)*
2. In alternativa, repository personalizzato: HACS > Repository personalizzati > `https://github.com/stefanodr/ha-conga-map`, tipo **Integrazione**.
3. Manuale: copia `custom_components/conga_map` in `/config/custom_components/`.

Riavvia Home Assistant, poi aggiungi **Conga Map** da Impostazioni > Dispositivi e servizi.

## Requisiti
Un progetto cloud sul portale sviluppatori Tuya con collegato l'account dell'app che mostra la mappa, e le API **IoT Core**, **Authorization Token Management** e **Sweeping Robot Open Service**. Servono Access ID, Access Secret, Device ID e data center.

## Entità
`camera.conga_map`, con gli attributi `cleaning_start`, `cleaning_duration_min`, `cleaned_area_m2`, `rooms`, `map_downloaded`, `last_update_ok`.

```yaml
type: picture-entity
entity: camera.conga_map
show_name: false
show_state: false
```

Nomi delle stanze e percorso: opzioni dell'integrazione (**Configura**).

## Limiti
- Mostra **l'ultima mappa salvata**, non la posizione in diretta.
- Controlla ogni 10 minuti. Per controllare subito, esegui `homeassistant.update_entity` sulla camera.
- Se scade l'abbonamento Tuya IoT Core la mappa non si aggiorna più. L'ultima immagine resta fino al riavvio di Home Assistant.
- Nessuna pulizia per stanza o per zona.
