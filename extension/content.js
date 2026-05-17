const button = document.createElement("button");
button.innerText = "💬 Ask Video";
button.style.position = "fixed";
button.style.bottom = "20px";
button.style.right = "20px";
button.style.zIndex = 9999;
button.style.padding = "10px";
button.style.background = "#22c55e";
button.style.color = "white";
button.style.borderRadius = "10px";

document.body.appendChild(button);

const chatBox = document.createElement("div");
chatBox.style.position = "fixed";
chatBox.style.bottom = "70px";
chatBox.style.right = "20px";
chatBox.style.width = "300px";
chatBox.style.height = "400px";
chatBox.style.background = "#0f172a";
chatBox.style.color = "white";
chatBox.style.display = "none";
chatBox.style.padding = "10px";
chatBox.style.zIndex = 9999;

chatBox.innerHTML = `
  <div id="messages" style="height:300px; overflow:auto;"></div>
  <input id="q" placeholder="Ask..." />
  <button id="send">Send</button>
`;

document.body.appendChild(chatBox);

button.onclick = () => {
  chatBox.style.display = chatBox.style.display === "none" ? "block" : "none";
  console.log("[yt-rag] toggled chat box", { visible: chatBox.style.display === "block" });
};

const sendBtn = document.getElementById("send");
const inputEl = document.getElementById("q");

if (!sendBtn || !inputEl) {
  console.error("[yt-rag] Missing UI elements:", { sendBtn, inputEl });
} else {
  sendBtn.onclick = async () => {
    const question = (inputEl.value || "").trim();
    const url = window.location.href;

    console.log("[yt-rag] clicked send", { video_url: url, question });

    if (!question) {
      console.warn("[yt-rag] Empty question");
      return;
    }

    const messages = document.getElementById("messages");
    if (!messages) {
      console.error("[yt-rag] Missing #messages container");
      return;
    }

    // optimistic UI
    messages.innerHTML += `<p><b>You:</b> ${question}</p>`;
    messages.innerHTML += `<p><b>AI:</b> <span id="yt-rag-status">Thinking...</span></p>`;

    try {
      const res = await fetch("http://127.0.0.1:8000/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          video_url: url,
          question
        })
      });

      let data;
      try {
        data = await res.json();
      } catch {
        const text = await res.text().catch(() => "");
        data = { error: `Non-JSON response (status ${res.status})`, raw: text };
      }

      console.log("[yt-rag] /ask response", { status: res.status, data });

      const statusEl = document.getElementById("yt-rag-status");
      const answerText = data?.answer || data?.detail || data?.error || "No answer";

      if (statusEl) {
        statusEl.textContent = answerText;
      } else {
        messages.innerHTML += `<p><b>AI:</b> ${answerText}</p>`;
      }

      inputEl.value = "";
    } catch (err) {
      console.error("[yt-rag] Fetch failed", err);
      const statusEl = document.getElementById("yt-rag-status");
      if (statusEl) statusEl.textContent = `Request failed: ${String(err)}`;
    }
  };
}


