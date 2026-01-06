# Todo List API

This project provides a RESTful API for managing todo tasks and users, designed to be easily integrated with any UI frontend.

---

## 🚀 Running the App

Make sure you have Python 3.8+ and install dependencies:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Start the server with:

```bash
uvicorn main:app --reload
```

The API will be available at: `http://localhost:8000`

---

## 🔑 Environment Variables

Create a `.env` file in the project root with your GROQ API key:

```
GROQ_API_KEY=your_groq_api_key_here
```

---

## 📡 API Usage Examples

### 1. Talk With Agent Endpoint

**POST** `/talk-with-agent`

Sample JSON body:

```json
{
  "username": "johnson",
  "message": "register user: johnson, 7789886543"
}
```

Other example messages:
- `"Change the status of my devops task as done"`
- `"Add these 2 tasks -> task 1: cpp, all concepts like oops multi threading etc as description and task 2: llms, RAG agents tools etc"`
- `"remove tasks related to programming languages"`
- `"Get all users and their information"`

#### Example curl call:

```bash
curl -X POST http://localhost:8000/talk-with-agent \
  -H "Content-Type: application/json" \
  -d '{
    "username": "johnson",
    "message": "remove tasks related to programming languages"
  }'
```

---

## 🖥️ Integrating with a UI (Sample JavaScript)

You can call the API from your frontend using fetch/Axios:

```js
fetch('http://localhost:8000/talk-with-agent', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    username: 'johnson',
    message: 'remove tasks related to programming languages'
  })
})
  .then(response => response.json())
  .then(data => console.log(data));
```

---

## 📄 Additional Notes
- Ensure your `.env` file is present and contains the correct GROQ API key before starting the server.
- The API is stateless and can be integrated with any frontend framework (React, Vue, Angular, etc.).

---

## 📬 Contact
For questions or issues, please open an issue in this repository.
