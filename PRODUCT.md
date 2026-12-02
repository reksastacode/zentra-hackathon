# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

delegated: FastAPI + SQLite + vanilla HTML/CSS/JS + Chart.js, served locally on Windows. No build step, so the demo survives a fresh laptop and an offline hotspot.

## Users

Maintenance technician or machine operator watching a lathe in a workshop, plus a demo audience evaluating the ZENTRA prototype. The technician needs to see the current condition and the signal behind it without reading a log first.

## Product Purpose

Show live condition status, vibration, and temperature from an ESP32-S3 edge device, keep pilot-grade history, and export CSV. Success means the dashboard reflects the machine within two seconds and survives a dropped WiFi link.

## Positioning

The anomaly score is computed on the ESP32, and the raw vibration waveform and temperature sit next to it. This is not a cloud-only dashboard and not a simulation.

## Operating Context

Windows laptop on a local WiFi hotspot; Mosquitto broker on the same laptop; ESP32-S3 publishes MQTT at 1 Hz; one lathe for the demo. The dashboard is used live during the demo and reviewed afterward.

## Capabilities and Constraints

- Status output is only NORMAL, ALERT, or DANGER.
- Telemetry at 1 Hz; waveform snapshots; PT100 temperature.
- Raw 1 Hz retained 30 days; 1-minute aggregates retained indefinitely; CSV export.
- The baseline is provisional until the lathe is calibrated. No fault-type claim.
- Assumption (inferred from the brief): one machine for the demo, while the schema supports more.
- Assumption (inferred from the brief): the interface language is Indonesian, matching the existing web reference.

## Brand Commitments

ZENTRA name; dark industrial surface; cyan instrument accent; green, amber, and red status colors. The existing Web-Zentra interface is the UI/UX reference, not a code base to preserve.

## Evidence on Hand

Real hardware documentation in `PROJECT_DOCUMENTATION.md` and `hardware/`; public SUBF dataset and PCA baseline in `Downloads/New ML`; no lathe calibration data yet.

## Product Principles

1. The live condition is the first thing on screen.
2. Show the signal, not only the verdict.
3. Never imply calibration that has not happened.
4. History and export are part of the product, not an afterthought.
5. The demo must survive a dropped WiFi link.
