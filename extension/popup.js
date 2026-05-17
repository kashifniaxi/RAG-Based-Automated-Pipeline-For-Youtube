async function getCurrentTabUrl() {
  let [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return tab.url;
}

document.getElementById("send").addEventListener("click", async () => {
  const question = document.getElementById("input").value;
  const url = await getCurrentTabUrl();

  const res = await fetch("http://127.0.0.1:8000/ask", {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify({
      video_url: url,
      question: question
    })
  });

  const data = await res.json();

  const messages = document.getElementById("messages");

  messages.innerHTML += `<p><b>You:</b> ${question}</p>`;
  messages.innerHTML += `<p><b>AI:</b> ${data.answer || data.error}</p>`;
});