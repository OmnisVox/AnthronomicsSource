import csv
import json
import sys
from pathlib import Path

BLACKLISTED_STATES = {"CORRUPT", "UNAUTHORIZED_OVERRIDE", "INVALID", "TAMPERED"}
VALID_STATES = {"ALLOCATING", "ROUTING", "AUDITING", "DELIVERING", "VERIFIED", "OPTIMIZING", "IDLE"}

def validate_row(row):
    """
    Deterministic fail-closed validation:
    1. Ingestion Gate: verify required keys and types.
    2. Rejection Correlation: drop blacklisted/anomalous states.
    3. Acceptance Correlation: enforce strict behavioral and morale boundaries.
    4. State Transition: return clean record or None.
    """
    try:
        tick = int(row["tick"])
        agent_id = str(row["agent_id"]).strip()
        state = str(row["state"]).strip().upper()
        morale = float(row["morale"])
        pos_x = float(row["pos_x"])
        pos_y = float(row["pos_y"])
    except (KeyError, ValueError, TypeError):
        return None

    # Rejection Correlation
    if state in BLACKLISTED_STATES or not agent_id:
        return None

    # Acceptance Correlation
    if state not in VALID_STATES:
        return None
    if not (0.0 <= morale <= 1.0):
        return None
    if tick < 0:
        return None

    return {
        "tick": tick,
        "agent_id": agent_id,
        "state": state,
        "morale": round(morale, 4),
        "posX": round(pos_x, 4),
        "posY": round(pos_y, 4),
    }

def parse_replay_to_json(csv_filepath, output_filepath):
    simulation_data = []
    dropped_count = 0

    with open(csv_filepath, mode="r", encoding="utf-8") as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            validated = validate_row(row)
            if validated is not None:
                simulation_data.append(validated)
            else:
                dropped_count += 1

    output_path = Path(output_filepath)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, mode="w", encoding="utf-8") as jsonfile:
        json.dump(simulation_data, jsonfile, indent=2)

    print(f"Processed {len(simulation_data)} valid records. Dropped {dropped_count} invalid records.")
    return simulation_data

if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else "data/sample_replay.csv"
    dst = sys.argv[2] if len(sys.argv) > 2 else "data/replay_data.json"
    parse_replay_to_json(src, dst)
