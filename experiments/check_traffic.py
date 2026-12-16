import traci
import sys

config = sys.argv[1]
duration = int(sys.argv[2])
traffic_lights = sys.argv[3:]

traci.start(["sumo", "-c", config])

try:
    lanes = {}
    seen_vehicles = {}
    max_queue = {}

    for light in traffic_lights:
        lanes[light] = set(
            traci.trafficlight.getControlledLanes(light)
        )

        seen_vehicles[light] = set()
        max_queue[light] = 0

    departed = 0
    arrived = 0

    while traci.simulation.getTime() < duration:

        traci.simulationStep()

        departed += traci.simulation.getDepartedNumber()
        arrived += traci.simulation.getArrivedNumber()

        for light in traffic_lights:

            queue = 0

            for lane in lanes[light]:

                vehicles = traci.lane.getLastStepVehicleIDs(lane)

                seen_vehicles[light].update(vehicles)

                queue += traci.lane.getLastStepHaltingNumber(lane)

            max_queue[light] = max(max_queue[light], queue)

    print("\n--- SIMULASYON SONUCLARI ---")

    print("Simulasyona giren arac:", departed)
    print("Rotasini tamamlayan arac:", arrived)

    for light in traffic_lights:

        print("\nKavsak:", light)
        print("Gozlemlenen farkli arac:", len(seen_vehicles[light]))
        print("Maksimum duran arac:", max_queue[light])

finally:
    traci.close()