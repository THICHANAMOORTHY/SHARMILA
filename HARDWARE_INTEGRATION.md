# BatteryChain AI — Hardware Integration & ESP32 Wiring Guide

> **Safety Notice:** BatteryChain AI is an **academic monitoring prototype**, not a certified automotive Battery Management System (BMS). Treat the protected 7.4V 2200mAh 2S lithium-ion pack's internal BMS/protection circuit as the primary electrical safety barrier. **Never** intentionally short-circuit, overcharge, deep-discharge, or overheat the physical battery—use the software simulator (`simulator/battery_simulator.py`) for fault scenarios.

---

## 1. Bill of Materials (Physical Prototype)

| Component | Purpose |
|---|---|
| ESP32 WROOM-32 | Main Wi-Fi microcontroller & edge telemetry node |
| Protected 7.4V 2200mAh 2S Li-ion pack | Monitored battery pack (with built-in protection PCB) |
| 8.4V 2S Li-ion charger | Compatible CC/CV charger for safe recharging |
| INA219 sensor module | High-side bus voltage & shunt current measurement (I2C) |
| DS18B20 (waterproof probe) | Battery surface temperature sensor (1-Wire + 4.7kΩ pull-up) |
| SHT31 sensor module | Ambient temperature & relative humidity (I2C) |
| EM-18 125 kHz RFID reader + tag | Battery tag identification (UART + 5V→3.3V divider) |
| SSD1306 0.96" OLED display | Local live readout (I2C) |
| LM2596 buck regulator | Steps 7.4V pack voltage down to 5V/3.3V logic rail |
| TB6612FNG motor driver + DC motor | Simulated EV traction load (locally controlled) |
| Buzzer + transistor driver | Audible local warning alert |
| Inline fuse + main power switch | Overcurrent hardware protection & manual isolation |

---

## 2. ESP32 Pin Mapping

| Signal | ESP32 GPIO | Notes |
|---|---|---|
| I2C SDA (INA219, SHT31, SSD1306) | `GPIO21` | Pull-ups on breakout boards (3.3V logic) |
| I2C SCL (INA219, SHT31, SSD1306) | `GPIO22` | Shared I2C bus (`0x40` INA219, `0x44` SHT31, `0x3C` OLED) |
| EM-18 RFID UART RX | `GPIO16` | **MUST** use a 5V→3.3V voltage divider or level shifter on EM-18 TX |
| DS18B20 Data | `GPIO4` | Requires 4.7 kΩ pull-up resistor to 3.3V |
| IR Sensor (optional RPM/load) | `GPIO27` | Digital input |
| Buzzer Control | `GPIO26` | Drive via NPN transistor + current-limiting resistor |
| TB6612FNG `AIN1` | `GPIO18` | Motor direction A |
| TB6612FNG `AIN2` | `GPIO19` | Motor direction B |
| TB6612FNG `PWMA` | `GPIO25` | Local PWM speed control |
| TB6612FNG `STBY` | `GPIO23` | Active HIGH enables motor driver |

---

## 3. Pre-Power Verification Checklist

1. **Motor Stall & Starting Current:** Measure DC motor stall current on a bench supply first. Ensure starting/stall current stays below the battery BMS cutoff, inline fuse rating, INA219 shunt rating (typically 3.2A continuous with default 0.1Ω shunt), and TB6612FNG continuous rating (1.2A continuous / 3.2A peak).
2. **LM2596 Dropout Check:** Confirm LM2596 input voltage (6.0V–8.4V from 2S pack) exceeds the 5V output + ~1.5V dropout across the entire discharge range; feed ESP32 `VIN` (5V) or regulated 3.3V safely.
3. **Current Sign Convention:** Wire INA219 `VIN+` toward battery positive and `VIN-` toward load/charger node so **positive current = discharge** and **negative current = charging**.
4. **RFID Level Shifting:** Confirm EM-18 TX voltage never exceeds 3.3V at `GPIO16`.

---

## 4. Firmware Configuration & Compilation

Firmware source lives at `firmware/esp32/batterychain_node/`:
1. Copy `include/secrets.h.example` to `include/secrets.h` (git-ignored).
2. Set `WIFI_SSID`, `WIFI_PASSWORD`, `API_BASE_URL`, `DEVICE_CODE`, `BATTERY_CODE`, and `DEVICE_API_KEY` (generated via the IoT Devices page or `POST /api/v1/iot/devices`).
3. Compile & flash using PlatformIO (`pio run -t upload` inside `firmware/esp32/batterychain_node/`).
   - *Environment Status:* PlatformIO (`pio`) and `arduino-cli` were not installed on the build workstation during software development; compilation against the ESP32 board package must be verified when PlatformIO/Arduino IDE is installed.

---

## 5. Local Laptop LAN Testing (Windows)

1. Find your laptop LAN IPv4 address in PowerShell: `ipconfig` (e.g., `192.168.1.100`).
2. Start the backend bound to all interfaces: `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
3. Allow inbound TCP port `8000` on Private networks in Windows Defender Firewall.
4. Set `#define API_BASE_URL "http://192.168.1.100:8000"` in `secrets.h` for LAN testing; switch to `https://` for cloud deployments.
