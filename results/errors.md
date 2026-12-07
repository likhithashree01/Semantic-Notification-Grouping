# Errors on validation streams (MiniLM, chosen settings)

Sort these into types for the report, e.g. shared generic word, terse calendar text, same person but different topic.

## Wrong merges (4 groups)

### person-43
- `person-43-vocal` · thread · **Gmail** Booking V63: Vocal recording V63 booked for tomorrow 14:00, booth 2.
- `person-43-bass` · thread · **Gmail** Booking B64: Bass recording B64 booked for Friday 14:00, booth 2.
- `person-43-vocal` · thread · **Calendar** V63 vocals: Thursday 14:00, Copper Studio booth 2.
- `person-43-bass` · thread · **Messages** B64 unchanged: Friday bass slot B64 remains at 14:00.

### person-46
- `person-46-outage-one` · thread · **PagerDuty** INC-601 opened: Checkout timeout incident INC-601 opened.
- `person-46-outage-one` · thread · **PagerDuty** INC-601 resolved: Checkout timeout incident INC-601 resolved.
- `person-46-outage-two` · thread · **PagerDuty** INC-602 opened: New checkout incident INC-602: certificate expired.
- `person-46-outage-two` · thread · **PagerDuty** INC-602 resolved: Replacement certificate restored checkout for INC-602.

### person-46
- `person-46-outage-one` · thread · **Slack** #checkout: INC-601: investigating database saturation.
- `person-46-outage-two` · thread · **Slack** #checkout: INC-602 is a certificate issue, not the earlier database timeout.

### person-47
- `person-47-leak` · thread · **Gmail** Ticket L90: Ceiling leak L90 assigned to plumber, visit Tuesday 09:00.
- `person-47-meter` · thread · **Gmail** Meter visit M91: Electricity meter reading M91 scheduled Tuesday 11:00.

## Wrong splits (10 topics)

### person-43-vocal
Part 1:
- `person-43-vocal` · thread · **Gmail** Booking V63: Vocal recording V63 booked for tomorrow 14:00, booth 2.
- `person-43-vocal` · thread · **Calendar** V63 vocals: Thursday 14:00, Copper Studio booth 2.
Part 2:
- `person-43-vocal` · thread · **Messages** V63 moved: Engineer unavailable at 14:00; V63 now starts at 16:00.
Part 3:
- `person-43-vocal` · thread · **Messages** V63 reminder: Your vocal recording V63 starts in 30 minutes.

### person-43-bass
Part 1:
- `person-43-bass` · thread · **Gmail** Booking B64: Bass recording B64 booked for Friday 14:00, booth 2.
- `person-43-bass` · thread · **Messages** B64 unchanged: Friday bass slot B64 remains at 14:00.
Part 2:
- `person-43-bass` · thread · **Calendar** B64 bass: Reminder: bass recording tomorrow at 14:00.

### person-44-kettle
Part 1:
- `person-44-kettle` · thread · **Gmail** Return R731: Return accepted for kettle R731; print the enclosed label.
Part 2:
- `person-44-kettle` · thread · **UPS** Return R731 scan: Kettle R731 handed to courier.
Part 3:
- `person-44-kettle` · thread · **Gmail** R731 refund: Refund of $48 for kettle return R731 has been issued.

### person-44-toaster
Part 1:
- `person-44-toaster` · thread · **Gmail** Purchase P732: Toaster order P732 paid: $48.
Part 2:
- `person-44-toaster` · thread · **UPS** P732 delivery: Toaster P732 scheduled for tomorrow morning.
- `person-44-toaster` · thread · **UPS** P732 delivered: Toaster P732 left at the side door.
- `person-44-toaster` · thread · **UPS** P732 delivered: Toaster P732 left at the side door.

### person-45-museum
Part 1:
- `person-45-museum` · thread · **Gmail** Visita M55: Tu visita accesible M55 es mañana a las 10:00.
- `person-45-museum` · thread · **Messages** M55 access: Your accessible museum tour M55 uses the east entrance.
- `person-45-museum` · thread · **Messages** Museum M55: Nos vemos en la entrada este para M55.
Part 2:
- `person-45-museum` · thread · **Calendar** M55 museum tour: Starts at 10:00; enter from the east.

### person-45-parcel
Part 1:
- `person-45-parcel` · thread · **Gmail** D56 shipped: Your bilingual dictionary parcel D56 has shipped.
Part 2:
- `person-45-parcel` · thread · **USPS** D56 delivered: Dictionary parcel D56 delivered to locker 8.

### person-46-outage-one
Part 1:
- `person-46-outage-one` · thread · **Gmail** INC-601 summary: Postmortem for INC-601 is ready for comments.
Part 2:
- `person-46-outage-one` · thread · **PagerDuty** INC-601 opened: Checkout timeout incident INC-601 opened.
- `person-46-outage-one` · thread · **PagerDuty** INC-601 resolved: Checkout timeout incident INC-601 resolved.
Part 3:
- `person-46-outage-one` · thread · **Slack** #checkout: INC-601: investigating database saturation.

### person-46-outage-two
Part 1:
- `person-46-outage-two` · thread · **PagerDuty** INC-602 opened: New checkout incident INC-602: certificate expired.
- `person-46-outage-two` · thread · **PagerDuty** INC-602 resolved: Replacement certificate restored checkout for INC-602.
Part 2:
- `person-46-outage-two` · thread · **Slack** #checkout: INC-602 is a certificate issue, not the earlier database timeout.

### person-47-leak
Part 1:
- `person-47-leak` · thread · **Gmail** Ticket L90: Ceiling leak L90 assigned to plumber, visit Tuesday 09:00.
Part 2:
- `person-47-leak` · thread · **Messages** L90 appointment: Tomorrow at 09:00 for leak ticket L90; please allow entry.
Part 3:
- `person-47-leak` · thread · **Gmail** L90 complete: Ceiling leak L90 repaired; ticket closed.
Part 4:
- `person-47-leak` · thread · **Messages** L90 arrival: Arriving in ten minutes for ceiling leak L90.

### person-47-meter
Part 1:
- `person-47-meter` · thread · **Gmail** Meter visit M91: Electricity meter reading M91 scheduled Tuesday 11:00.
Part 2:
- `person-47-meter` · thread · **Messages** M91 access: Meter reading M91 in fifteen minutes; access required.
