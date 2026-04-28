# Writers Room — A Python + AI Walkthrough for Curious 5th Graders

Welcome! This is a tour of a real Python program called **Writers Room**. It uses AI to make a bunch of pretend authors sit around a table and write a story together. We're going to look at small pieces of the actual code and explain what every part means.

By the end you'll know:

- What a **variable** and a **function** and a **class** are
- What an **AI agent** is, and how Python talks to one
- How a program **remembers** things, **waits**, and **tries again** when something goes wrong
- How big programs are split into small pieces called **modules**

You don't need to type anything to follow along. Just read the code blocks and the explanations under them.

---

## Lesson 1 — The big picture

Imagine 6 famous writers sitting around a kitchen table. You give them a story idea. They take turns writing one paragraph each. After every round, a "Producer" gives each writer a score from 1 to 10. After several rounds, the highest-score writer wins.

That's the whole game! Now here's the twist: the writers aren't real people. Each one is an **AI agent** — a computer program that talks to an AI model on the internet and pretends to be that author.

Our Python code is the "host" that:

1. Sets up the table and the writers
2. Asks each writer for their next paragraph
3. Asks the Producer to score them
4. Saves the finished story to a file

The code that runs the AI writers lives in a file called `lib/agents.py`. Let's look at it.

---

## Lesson 2 — Variables: giving things names

A **variable** is a name you give to a piece of information so you can use it later. In Python you make one with an equals sign:

```python
name = "Stephen King"
temperature = 0.9
max_tokens = 300
```

Three variables. The first holds a piece of **text** (called a *string*). The second and third hold **numbers**. Now anywhere in the program we can write `name` instead of typing `"Stephen King"` again.

Why those names? Because good variable names tell you what's inside. `name` holds a name. `temperature` is how creative the AI should be (we'll explain that later). `max_tokens` is how long the AI's answer is allowed to be.

> **Try it in your head:** if you saw `x = 0.9` instead of `temperature = 0.9`, would you know what `x` was? Probably not. That's why programmers care about good names.

---

## Lesson 3 — Functions: little machines that do a job

A **function** is a small machine. You feed it some stuff, it does work, and it gives something back. Here's a real one from `main.py`:

```python
def print_agent_response(agent_name, response, color):
    print(f"\n{color}+-- {agent_name.upper()} {'-' * (55 - len(agent_name))}")
    print(f"{color}|")
    for line in response.split("\n"):
        print(f"{color}|  {line}")
    print(f"{color}+{'-' * 58}\n")
```

Let's read it like English:

- `def` means "I'm defining a new function." Its name is `print_agent_response`.
- The things in parentheses — `agent_name`, `response`, `color` — are called **parameters**. They're the stuff you feed in.
- Everything indented underneath is the function's **body** — the steps it follows.
- `print(...)` puts text on the screen.
- The `f"..."` is called an **f-string**. It lets you stick variables right inside text by wrapping them in curly braces. `f"Hello {name}"` becomes `Hello Stephen King`.

So when somewhere else in the program we write:

```python
print_agent_response("Stephen King", "It was a dark and stormy night.", Fore.RED)
```

…this little machine springs into action and prints a fancy red box on the screen with Stephen King's name on top and his sentence inside.

---

## Lesson 4 — Classes: blueprints for things

What if you want **lots** of writers — Stephen King, H.P. Lovecraft, Rod Serling — and they all behave the same way but have different names and personalities?

You could write the same code over and over. But that's a lot of typing. Instead, Python lets you make a **class**, which is a blueprint. Then you can stamp out as many copies as you want.

Here's the start of the `Agent` class from `lib/agents.py`:

```python
class Agent:
    """An AI agent with a specific personality and model."""

    def __init__(self, name, model, system_prompt, runtime_config,
                 temperature=0.9, max_tokens=300, window_size=15):
        self.name = name
        self.model = model
        self.system_prompt = system_prompt
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.window_size = window_size
        self.runtime_config = runtime_config
```

Reading it slowly:

- `class Agent:` says "I'm making a blueprint named `Agent`."
- The triple-quoted line `"""..."""` is a **docstring** — a note for humans saying what this class is for.
- `def __init__(self, ...)` is a special function called the **constructor**. It runs once when you stamp out a new copy.
- `self` is a way of saying "this particular copy." So `self.name = name` means "save the name onto this particular agent."

Now you can make a brand-new writer like this:

```python
king = Agent(
    name="Stephen King",
    model="anthropic/claude-haiku",
    system_prompt="You are Stephen King. Write spooky stuff.",
    runtime_config=config,
)

lovecraft = Agent(
    name="H.P. Lovecraft",
    model="anthropic/claude-haiku",
    system_prompt="You are H.P. Lovecraft. Write cosmic horror.",
    runtime_config=config,
)
```

Two writers, made from the same blueprint. They have different names and personalities, but they can both do everything the `Agent` class knows how to do.

> **The big word:** this style of programming is called **object-oriented**. Each thing you stamp out (`king`, `lovecraft`) is called an **object**.

---

## Lesson 5 — Talking to an AI

OK here's the magic part. How does Python actually talk to an AI? Like this:

```python
self.client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=runtime_config.openrouter_api_key,
)
```

`OpenAI(...)` builds a little **client** — think of it like a walkie-talkie. The `base_url` is the address of the AI service on the internet (in our case, a service called OpenRouter that lets us talk to many different AIs). The `api_key` is like a password that says "yes, I'm allowed to use this."

Then later, when we want to ask the AI a question:

```python
response = self.client.chat.completions.create(
    model=self.model,
    messages=messages,
    max_tokens=self.max_tokens,
    temperature=self.temperature,
)
```

This is a **method call** — we're telling the walkie-talkie: *"Hey, please make a chat completion. Use this model. Here are the messages so far. Don't write more than `max_tokens` words. Be this creative (`temperature`)."*

A few seconds later, `response` holds whatever the AI wrote back. We pull the actual text out like this:

```python
raw_message = response.choices[0].message.content
```

Translation: *"In the response, look at the first choice (`[0]`), then its message, then the content of that message."* Now `raw_message` is a regular Python string we can use.

### What's `temperature`?

It's a knob from 0 to 2 that controls how wild the AI's answers are.

- `temperature = 0` → boring and predictable
- `temperature = 0.9` → creative and surprising (good for writing stories!)
- `temperature = 2` → totally random gibberish

### What's `max_tokens`?

Tokens are little chunks of words. `max_tokens = 300` roughly means "don't write more than about 200 words." We set a limit so the AI doesn't ramble forever (and so we don't spend too much money — every word costs a tiny bit).

---

## Lesson 6 — Lists and dictionaries: holding bunches of stuff

A **list** holds things in order, like a line of kids at recess:

```python
scores = [7, 8, 9, 6, 10]
```

A **dictionary** holds things by name, like a school yearbook (look up "Sam" and find Sam's photo):

```python
agent_info = {
    "name": "Stephen King",
    "color": "#FF0000",
    "specialty": "horror",
}
```

You read the dictionary by writing the name in square brackets:

```python
print(agent_info["name"])   # prints: Stephen King
```

Our program builds a list of dictionaries to remember every message in the story so far:

```python
messages = [
    {"role": "system", "content": "You are Stephen King."},
    {"role": "user",   "content": "Write a scary opening sentence."},
    {"role": "assistant", "content": "The phone rang at 3 a.m."},
]
```

Each item is one message. `role` says who's talking — the system (instructions), the user (us), or the assistant (the AI). This list is called the **conversation history**, and we send it to the AI every time so it remembers what was said before. AIs have no memory of their own — we have to remind them every single time!

---

## Lesson 7 — Loops and `if`: making decisions

A **loop** does the same thing over and over for each item in a list:

```python
for line in response.split("\n"):
    print(f"|  {line}")
```

This says: *"Take the response, split it into lines wherever there's a newline, then for each line, print it with a `|` in front."*

An **`if` statement** makes a choice:

```python
if raw_message is None:
    return AgentResult.failure(f"{self.name} returned no content")
```

Read it as: *"If the AI sent back nothing, give up and report a failure."* The `is None` part is Python's way of asking "is this empty / nothing?"

You can also stack choices:

```python
if rank == 1:
    medal = "1st"
elif rank == 2:
    medal = "2nd"
elif rank == 3:
    medal = "3rd"
else:
    medal = f"{rank}th"
```

`elif` means "else if." `else` is the catch-all at the bottom. So `rank = 5` would land in the `else` and `medal` would be `"5th"`.

---

## Lesson 8 — When things go wrong: try, except, and retry

The internet is flaky. Sometimes when we ask the AI for a story, the answer never arrives, or the service is overloaded. Python has a way to **try** something risky and **catch** the problem if it fails:

```python
try:
    response = self.client.chat.completions.create(...)
    # ... use the response ...
except RateLimitError as e:
    print(f"Too many requests! Waiting...")
```

- `try:` means "attempt this, but be ready for trouble."
- `except RateLimitError as e:` means "if the trouble is specifically a `RateLimitError`, catch it and call it `e`."

In Writers Room we go further — if the AI is busy, we **wait and try again**:

```python
for attempt in range(max_retries):
    try:
        response = self.client.chat.completions.create(...)
        return AgentResult.success(response)
    except _RETRYABLE_ERRORS as e:
        if attempt < max_retries - 1:
            sleep_time = 5 * (2 ** attempt)   # 5, 10, 20 seconds
            time.sleep(sleep_time)
            continue
        return AgentResult.failure(f"failed - {e}")
```

What's happening:

- `for attempt in range(max_retries):` loops 3 times (because `max_retries = 3`).
- Each time we `try` calling the AI.
- If it works, we `return` the result and stop.
- If it fails with a "you're going too fast" error, we sleep and `continue` to the next attempt.
- `5 * (2 ** attempt)` is "5 times 2 to the power of attempt" — so we wait 5, then 10, then 20 seconds. This pattern is called **exponential backoff** and it's polite — every time we fail, we wait longer before bothering the server again.

---

## Lesson 9 — How a whole story round actually plays out

Now that you've seen the building blocks, here's the big picture loop (simplified) from `lib/session.py`:

```python
for round_num in range(1, total_rounds + 1):
    for agent_info in self.agents:
        agent = agent_info["agent"]
        response = agent.generate_response(self.conversation_history)

        if not response.ok:
            continue   # this writer failed, skip them this round

        self.conversation_history.append({
            "role": "assistant",
            "content": response.content,
            "name": agent_info["name"],
        })

    # After every writer has gone, the Producer scores the round.
    self._run_producer_turn(round_num)
```

In English:

1. For each round (1, 2, 3, ...):
2. For each writer at the table:
3. Ask the writer for their next paragraph.
4. If they failed, skip them.
5. Otherwise, save what they wrote into the conversation history.
6. After everyone has written, ask the Producer to score the round.

That's the whole game! Everything else in the project is just polish — saving the final story to a file, showing pretty colors on the screen, letting you watch it happen in a web browser, and so on.

---

## Lesson 10 — Why split the code into many files?

When you peeked at `lib/`, you saw a bunch of files: `agents.py`, `session.py`, `pipeline.py`, `story_state.py`, and so on. Each one is called a **module**, and each one does one job:

| File                  | What it does                                          |
| --------------------- | ----------------------------------------------------- |
| `agents.py`           | The blueprint for an AI writer                        |
| `personalities.py`    | The personality text for each writer                  |
| `session.py`          | Runs the whole story session, round by round          |
| `story_state.py`      | Remembers what's happened in the story                |
| `pipeline.py`         | Makes marketing copy after the story is done          |
| `voice.py`            | (Experimental) reads stories out loud                 |
| `web/app.py`          | The website you can use to watch a session live       |

Why split it up? Because a giant 5,000-line file is impossible to read or fix. When each file does one thing, you always know where to look. This is one of the most important habits you can learn as a programmer.

---

## Lesson 11 — A word about AI automation

This whole project is an example of **AI automation**: using regular code to coordinate AI workers so they do useful work together without you having to babysit every step. The pattern is always the same:

1. **Set things up.** Configure who the AI workers are and what they should do.
2. **Loop.** Run a small step over and over.
3. **Decide.** Use `if` statements to handle good results, bad results, and weird edge cases.
4. **Remember.** Keep a list (the conversation history) so the AI knows what happened before.
5. **Save.** Write the final result to a file so people can use it.

If you understand those five steps, you understand AI automation. The rest is just learning more Python tricks to do each step better.

---

## What to try next

Pick one of these and ask a grown-up to help you:

- **Read the personalities.** Open `lib/personalities.py` and find the system prompt for one of the writers. Can you tell what makes that writer different from the others?
- **Change a knob.** Find `temperature=0.9` and try changing it to `0.2`. Run a session and see if the stories get more boring. Change it back when you're done.
- **Write your own writer.** Use the `Agent` blueprint to make a new writer with their own personality (maybe a pirate, or a robot, or your favorite teacher).
- **Trace a round.** Print out `self.conversation_history` after one round and see what's actually in there.

Have fun! Programming is just teaching the computer to do things in order, one tiny step at a time. You already know how to give instructions — now you're learning the computer's language for them.
