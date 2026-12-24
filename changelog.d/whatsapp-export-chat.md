### Added
- `logbook add "WhatsApp Chat - ….zip"` reads what WhatsApp's own *Export chat* gives, from an iPhone or an
  Android phone, with or without media, and no backup: one `message/v1` line per message. `--me` says
  which one is you in a group, `--date-order` how a short chat writes its dates; a message Beeper or a
  phone backup brought already is left out ([docs/adapters/whatsapp-export.md](docs/adapters/whatsapp-export.md)).
