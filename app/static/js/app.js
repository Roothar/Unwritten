"use strict";

async function showStatus() {
  const status = document.getElementById("status");
  try {
    const response = await fetch("api/health");
    if (!response.ok) throw new Error(response.statusText);
    const health = await response.json();
    status.textContent = `Server ${health.version} is running. Pack format ${health.pack_format}.`;
  } catch (error) {
    status.textContent = "The server did not answer.";
  }
}

showStatus();
