"""Build docs/src/AI_202_Capstone_Video_Demonstration_Guide.md. The times are added up from the step durations.

The questions, accounts and results are the ones that scripts/demo_check.py tests in a real browser.
"""

from pathlib import Path

SITE = "http://localhost:3000"
REPO = "https://github.com/prabhat-kale-nss/enterprise-rag-copilot"
MAIN = f"{REPO}/blob/main"
PASSWORD = "Northwind-Demo-2026"
GITHUB = "Your own GitHub account (already signed in)"
LEAVE = "How many days of paid annual leave do full-time employees receive?"
BAND = "What is the maximum of the salary band for grade G5?"
WARNING = "How long does a written warning stay on file?"

# tab: (address, account, how it looks before recording)
TABS = {
    1: (REPO, GITHUB, "The project page on GitHub, scrolled to the top"),
    2: (SITE, "`ret.hr.employee`", "**Not signed in.** You sign in during the video"),
    3: (SITE, "`log.hr.employee`", "Signed in, Chat page"),
    4: (SITE, "`ret.hr.manager`", "Signed in, Chat page"),
    5: (SITE, "`ret.hr.reviewer`", "Signed in, Reviews page"),
    6: (SITE, "`ret.hr.auditor`", "Signed in, Monitoring page"),
    7: (f"{MAIN}/docs/src/EVALUATION_REPORT.md", GITHUB, "The evaluation report"),
    8: (f"{MAIN}/docker-compose.yml", GITHUB, "The Docker Compose file"),
    9: (f"{MAIN}/deploy/docker/api.Dockerfile", GITHUB, "The Dockerfile of the backend"),
    10: (f"{MAIN}/deploy/k8s/04-api.yaml", GITHUB, "A Kubernetes file, with the other files in the list on the left"),
    11: (f"{MAIN}/.github/workflows/ci.yml", GITHUB, "The CI workflow file"),
    12: (f"{REPO}/actions", GITHUB, "The list of CI runs"),
}

# (part, title, seconds, tabs, type, click, expected, speech)
STEPS = [
    ("Introduction", "Say what the project is", 35, [1], "Nothing", "Nothing. Show the top of the page",
     "The project name enterprise-rag-copilot and the list of folders",
     "Hello. This is my AI 202 capstone project, the Enterprise RAG Copilot. In many companies, people lose time searching for answers in long policy documents. My copilot answers their questions in simple English and shows where each answer comes from. In my example, two companies use the same system: Northwind Retail and Northwind Logistics. Each company sees only its own documents."),
    ("Architecture and project structure", "Show the folders", 40, [1], "Nothing",
     "Nothing. Scroll down slowly to the table with the heading \"Where things are\"",
     "A table with the folders and what each one contains",
     "Here are the main folders. The backend folder has the server, written in Python with FastAPI. LangGraph controls the steps of each answer. Qdrant is the vector database that finds the right text. The frontend folder has the website that employees use, and there is also a Streamlit version. The data folder has the company documents. They are all synthetic. The AI model runs on my own computer, so it is free."),
    ("Working application", "Sign in as an employee", 20, [2], f"Password: `{PASSWORD}`",
     "Open the list \"Demo account\" and choose `ret.hr.employee (Employee)`. Type the password. Click **Sign in**",
     "The Chat page. At the top right: Aarav Sharma, Employee, HR, Northwind Retail",
     "Now I open the application. I sign in as an employee of Northwind Retail. At the top right, you can see the name, the role and the company."),
    ("Working application", "Ask a question", 25, [2], f"`{LEAVE}`", "**Ask**",
     "The green label **Answered**. The answer says 24 days. Below it is the source [1] Leave Policy",
     "I ask how many days of paid annual leave employees receive. The copilot searches the documents, writes an answer and checks it. The answer is twenty-four days."),
    ("Working application", "Open the source", 20, [2], "Nothing",
     "The line that starts with **[1] Leave Policy**, under the answer. Afterwards, click **Close**",
     "A window with the section, the version, the document ID and the original text",
     "Every answer has a source that I can click. Here is the original text from the Leave Policy, with the section and version. So I can check the answer myself."),
    ("Working application", "Ask the same question in the other company", 25, [3], f"`{LEAVE}`", "**Ask**",
     "The label **Answered**. This time the answer says 21 days. At the top right: Northwind Logistics",
     "This user works for the other company, Northwind Logistics. I ask the same question. Now the answer is twenty-one days, because this company has its own policy. The two companies never see each other's documents."),
    ("Working application", "Ask for restricted information", 20, [2], f"`{BAND}`", "**Ask**",
     "The label **Not in knowledge base**. No salary is shown",
     "Back to the retail employee. I ask about a salary band. Only managers may read this document. The employee gets no answer, and the copilot does not guess."),
    ("Working application", "Ask the same question as a manager", 25, [4], f"`{BAND}`", "**Ask**",
     "The label **Answered**. The answer contains 1,700,000. The source is the Salary Band Guide",
     "Now I ask the same question as the HR manager of the same company. The manager has permission, so the answer appears with its source. The server checks these permissions, not the web page."),
    ("Human review and feedback", "Ask a sensitive question", 20, [2], f"`{WARNING}`", "**Ask**",
     "The label **Pending review**. No answer is shown yet",
     "Some questions are sensitive, for example about a written warning. The copilot does not answer directly. The status is Pending review, because a person must check it first."),
    ("Human review and feedback", "Approve the answer", 20, [5], "Nothing",
     "**Reviews** at the top. Then **Approve** under the question",
     "The question with a draft answer that says 12 months. After the click, a message starts with \"Approved.\"",
     "This is the reviewer. Reviewers can only use this review queue. I see the question, the source and the draft answer. It is correct, so I approve it."),
    ("Human review and feedback", "See the answer and give feedback", 20, [2], "Nothing",
     "Wait up to 5 seconds until the answer appears. Under this last answer, click **Helpful** and then **Send feedback**",
     "The label changes to **Answered**, with 12 months. Then the message \"Thank you. Your feedback has been recorded.\"",
     "The employee can now see the approved answer. I click Helpful and send my feedback. The system saves it together with the answer."),
    ("Monitoring and evaluation", "Show the monitoring", 25, [6], "Nothing", "**Refresh**, at the top right of the page",
     "Eight boxes with real numbers. Your numbers will be different from any example",
     "This is the monitoring page for the auditor. It shows the number of requests, the response time, the estimated cost, the errors, the review queue, the feedback and the blocked attacks. These are real numbers from this application."),
    ("Monitoring and evaluation", "Show the test results", 25, [7], "Nothing",
     "Nothing. Scroll to the table under \"Results before and after the improvement\"",
     "The table with the rows Before and After. In the row After: 0.952, 25 of 25 and 37 of 37",
     "This is my evaluation report. In the final version, all thirty-seven test questions got the correct status. Faithfulness is 0.95. It measures whether answers match the documents. Context precision went down, so there is still something to improve."),
    ("Docker, Kubernetes and CI files", "Show the Docker files", 20, [8, 9], "Nothing",
     "Nothing. Show Tab 8 for about 10 seconds, then Tab 9",
     "First `docker-compose.yml`, then `api.Dockerfile`",
     "These files are for Docker. A Dockerfile describes how to pack one part of the application. The Compose file starts all parts together."),
    ("Docker, Kubernetes and CI files", "Show the Kubernetes files", 20, [10], "Nothing",
     "Nothing. Point the mouse at the files in the folder `k8s` in the list on the left",
     "The file `04-api.yaml` and the names of the other Kubernetes files",
     "These Kubernetes files describe how to run the application on a cluster. They are prepared, but I have not deployed them, so I do not claim a working deployment."),
    ("Docker, Kubernetes and CI files", "Show the CI workflow", 25, [11, 12], "Nothing",
     "Nothing. Show Tab 11 for about 10 seconds, then Tab 12",
     "First the workflow file, then the list of runs. Look at the symbol next to the newest run **before** you record",
     None),
    ("Conclusion", "Close the video", 35, [2], "Nothing", "Nothing", "The chat with the approved answer",
     "To summarise: the Enterprise RAG Copilot answers questions from company documents and always shows its source. It keeps two companies separate and respects the role of every user. Sensitive questions go to a person. Feedback, monitoring and tests help to improve it. The next step is to deploy it on Kubernetes. Thank you for watching."),
]
CI_GREEN = "This workflow runs on GitHub after every push. It runs the tests, the permission checks, the security attacks and the image build. Here is the real run, and it was successful."
CI_OPEN = "This workflow is made to run on GitHub after every push. It covers the tests, the permission checks, the security attacks and the image build. A successful run on GitHub is not verified yet."

EXTRA = [
    ("Upload", 30, "Title: `Volunteering Policy`",
     "**Documents**. Type the title. Click **Choose File**, select `Volunteering_Policy_v1.docx` and click **Open**. Click **Upload**",
     "The message \"Uploaded Volunteering Policy, version 1.0.\"",
     "I am now the Department Admin. Only this role can change documents. I upload a new policy, and the copilot can use it immediately."),
    ("Update", 30, "In \"Find a document\": `Volunteering`",
     "**Update** in the row of the policy. Click **Choose File**, select `Volunteering_Policy_v2.docx` and click **Open**. Click **Save new version**",
     "The message \"Updated Volunteering Policy, version 2.0.\"",
     "The policy has changed, so I upload version two. The system removes the old text from the search."),
    ("Delete", 15, "Nothing", "**Delete** in the row of the policy. Click **OK**",
     "The message \"Deleted Volunteering Policy.\"",
     "Finally, I delete the policy. All of its content is removed from the search."),
]


def clock(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}"


def card(rows: list[tuple[str, str]]) -> str:
    return "| Item | What to do |\n| --- | --- |\n" + "\n".join(f"| {a} | {b} |" for a, b in rows)


def build() -> str:
    total = sum(s[2] for s in STEPS)
    tab_rows = "\n".join(f"| {n} | {url} | {user} | {state} |" for n, (url, user, state) in TABS.items())
    out = [f"""# 7-Minute Video Guide

AI 202 Capstone: Enterprise RAG Copilot

The video takes about {total // 60} minutes and has {len(STEPS)} short steps. Each step tells you which tab to open, what to click, what you will see and what to say.

# Before you record

## 1. Check that the application is running

Open {SITE} in Chrome. If you see the page "Northwind Copilot", the application is running.

If the page does not open, start the application:

1. Open the project folder in VS Code.
2. In the menu at the top, choose Terminal, then New Terminal.
3. Type these two lines. Press Enter after each line.

```
Set-ExecutionPolicy -Scope Process Bypass
.\\start.ps1
```

4. Wait for the text "Everything is running". Do not close this window. You may minimise it.

## 2. Open the 12 browser tabs in this order

Press Ctrl+T for a new tab, then copy the address. Do not use "Duplicate tab". Each tab keeps its own sign-in.

| Tab | Address | Account | Before recording |
| --- | --- | --- | --- |
{tab_rows}

To sign in to the application in tabs 3, 4, 5 and 6: open the list "Demo account", choose the account from the table, type the password and click Sign in. The password is the same for every account: `{PASSWORD}`

The GitHub project is private. Sign in to GitHub in the same browser first, otherwise tabs 1 and 7 to 12 show "Page not found".

## 3. Warm up the AI model

The first answer after a start is slow. In Tab 3, ask `How often must passwords be changed?` and wait for the answer.

## 4. Checklist

- Tab 2 shows the sign-in page.
- Tabs 3 to 6 are signed in with the correct account.
- In Tab 12, you have looked at the result of the newest run. You need it for step 16.
- The questions from the list below are in a text file, ready to copy.
- Notifications, email and chat programs are closed.
- The browser zoom is 110 percent (Ctrl and +).
- You have tested the microphone.

Questions to copy:

1. {LEAVE}
2. {BAND}
3. {WARNING}

To record the screen in Windows 11, press Windows+Shift+S, choose the video camera, select the browser window and click Start.

Start speaking when you click Ask. An answer takes about 3 to 10 seconds. If it takes longer, wait calmly. You can practise as often as you like. Older questions stay in the chat, and this is not a problem.

# The recording"""]
    now, part = 0, ""
    for n, (p, title, secs, tabs, typed, click, expected, speech) in enumerate(STEPS, start=1):
        if p != part:
            part = p
            length = sum(s[2] for s in STEPS if s[0] == p)
            out.append(f"## {p} ({clock(now)} to {clock(now + length)})")
        say = f'**Say:** "{speech}"' if speech else (
            f'**Say this only if the newest run has a green tick:** "{CI_GREEN}"\n\n'
            f'**Say this in every other case:** "{CI_OPEN}"')
        out.append(f"### Step {n}: {title}\n\n" + card([
            ("Time", f"{clock(now)} to {clock(now + secs)}"),
            ("Open", " and then ".join(f"**Tab {t}**" for t in tabs)),
            ("Address", " and then ".join(TABS[t][0] for t in tabs)),
            ("Account", TABS[tabs[0]][1]), ("Type", typed), ("Click", click), ("You will see", expected)]) + f"\n\n{say}")
        now += secs
    out.append(f"""# After the recording

1. Watch the video once and check the sound.
2. Go to the window with the text "Everything is running".
3. Click in it and press Ctrl+C once. The application stops safely. Your data stays saved.

# If something goes wrong

| Problem | What to do |
| --- | --- |
| An answer takes more than 20 seconds | Wait. Close other large programs before the next try |
| "The server cannot be reached" | Start the application again with `.\\start.ps1` and reload the tab |
| The review queue is empty in step 10 | Click **Reviews** again. In Tab 2, the question must show Pending review first |
| The approved answer does not appear in step 11 | Wait 5 seconds or click **Chat** |
| You are signed out | Sign in again in the same tab |
| GitHub shows "Page not found" | Sign in to GitHub in this browser |
| You make a mistake while speaking | Wait two seconds, say the sentence again and cut the mistake later |

# Optional extra: upload, update and delete a document (75 seconds)

**Please read this.** The assignment lists these three actions for the demonstration (deliverable D8, planned for 10 minutes). The 7-minute video does not include them. If your assessor follows the list strictly, add this part after step 8. The video then takes about {clock(total + 75)} minutes.

Preparation: open one more tab with {SITE} and sign in as `ret.hr.admin` with the password `{PASSWORD}`. The two files are in the project folder under `data\\demo_uploads`.""")
    for title, secs, typed, click, expected, speech in EXTRA:
        out.append(f"### {title} ({secs} seconds)\n\n" + card([
            ("Open", "The extra tab"), ("Address", SITE), ("Account", "`ret.hr.admin`"), ("Type", typed), ("Click", click),
            ("You will see", expected)]) + f'\n\n**Say:** "{speech}"')
    return "\n\n".join(out) + "\n"


if __name__ == "__main__":
    target = Path(__file__).resolve().parents[1] / "docs" / "src" / "AI_202_Capstone_Video_Demonstration_Guide.md"
    target.write_text(build(), encoding="utf-8", newline="\n")
    speech = [(len((s[7] or CI_OPEN).split()), s[2]) for s in STEPS]
    print("length", clock(sum(s for _, s in speech)), "words", sum(w for w, _ in speech))
    print("words per minute for each step:", [round(w / s * 60) for w, s in speech])
