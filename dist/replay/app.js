const FALLBACK_DATA = [
  { tick: 0, agent_id: "AGT-001", state: "ALLOCATING", morale: 0.85, posX: 12.5, posY: 40.2 },
  { tick: 0, agent_id: "AGT-002", state: "ROUTING", morale: 0.78, posX: 45.0, posY: 22.8 },
  { tick: 0, agent_id: "AGT-003", state: "AUDITING", morale: 0.92, posX: 70.1, posY: 65.4 },
  { tick: 1, agent_id: "AGT-001", state: "ALLOCATING", morale: 0.88, posX: 15.2, posY: 41.0 },
  { tick: 1, agent_id: "AGT-002", state: "DELIVERING", morale: 0.81, posX: 48.3, posY: 25.1 },
  { tick: 1, agent_id: "AGT-003", state: "AUDITING", morale: 0.94, posX: 70.5, posY: 66.0 },
  { tick: 2, agent_id: "AGT-001", state: "VERIFIED", morale: 0.91, posX: 18.0, posY: 42.5 },
  { tick: 2, agent_id: "AGT-002", state: "DELIVERING", morale: 0.84, posX: 52.0, posY: 28.9 },
  { tick: 2, agent_id: "AGT-003", state: "OPTIMIZING", morale: 0.95, posX: 71.2, posY: 67.3 }
];

let replayData = [];

async function init() {
  try {
    const res = await fetch("data/replay_data.json");
    if (!res.ok) throw new Error("Failed to load JSON");
    replayData = await res.json();
  } catch (e) {
    console.warn("Using fallback replay data (serve via local HTTP server to load JSON dynamically).");
    replayData = FALLBACK_DATA;
  }

  const ticks = [...new Set(replayData.map(d => d.tick))].sort((a, b) => a - b);
  const slider = document.getElementById("tickSlider");
  slider.min = ticks[0] ?? 0;
  slider.max = ticks[ticks.length - 1] ?? 0;
  slider.value = slider.min;

  slider.addEventListener("input", () => renderTick(Number(slider.value)));
  renderTick(Number(slider.value));
}

function renderTick(tick) {
  document.getElementById("tickValue").textContent = tick;
  const agents = replayData.filter(d => d.tick === tick);

  document.getElementById("agentCount").textContent = agents.length;
  const avgMorale = agents.length
    ? (agents.reduce((sum, a) => sum + a.morale, 0) / agents.length).toFixed(2)
    : "0.00";
  document.getElementById("avgMorale").textContent = avgMorale;

  const tbody = document.getElementById("agentTableBody");
  tbody.innerHTML = agents.map(a => `
    <tr>
      <td><strong>${a.agent_id}</strong></td>
      <td>${a.state}</td>
      <td>${(a.morale * 100).toFixed(0)}%</td>
      <td>(${a.posX.toFixed(1)}, ${a.posY.toFixed(1)})</td>
    </tr>
  `).join("");

  drawCanvas(agents);
}

function drawCanvas(agents) {
  const canvas = document.getElementById("mapCanvas");
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);

  // Subtle grid
  ctx.strokeStyle = "#21262d";
  ctx.lineWidth = 1;
  for (let x = 0; x <= canvas.width; x += 50) {
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, canvas.height);
    ctx.stroke();
  }
  for (let y = 0; y <= canvas.height; y += 50) {
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(canvas.width, y);
    ctx.stroke();
  }

  // Draw agents
  agents.forEach(a => {
    const x = (a.posX / 100) * canvas.width;
    const y = (a.posY / 100) * canvas.height;

    ctx.fillStyle = "#3fb950";
    ctx.beginPath();
    ctx.arc(x, y, 7, 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = "#e6edf3";
    ctx.font = "12px sans-serif";
    ctx.fillText(a.agent_id, x + 10, y + 4);
  });
}

init();
