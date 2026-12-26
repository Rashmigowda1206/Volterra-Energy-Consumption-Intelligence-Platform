# VOLTERRA IoT Simulation Engine

Implemented in `backend/app/services/simulator_service.py`.

## Device Categories
- `smart_meter`, `industrial_meter`, `building_meter`, `hvac_sensor`, `lighting_sensor`, `appliance_sensor`

## Realistic Load Profiles
Rather than generating uniform random numbers, the engine models:
- **Nighttime standby** (00:00–05:00): low base draw (~10–20% rated capacity)
- **Morning ramp-up** (06:00–09:30): Gaussian breakfast/startup curve
- **Daytime commercial/industrial shift** (08:00–18:00): sinusoidal peak demand
- **Evening residential peak** (18:00–22:00): cooking/lighting/HVAC curve
- **Weekday vs Weekend differentiation**: commercial/industrial loads drop on weekends while residential rises
- **Fault Injection Profiles**: `spike` (1.45x–1.85x surge), `night_waste` (75–90% continuous load), `offline` (disconnection + alert)

All emitted payloads are explicitly tagged `origin_type: "SIMULATED"` and `is_simulated: true`.
