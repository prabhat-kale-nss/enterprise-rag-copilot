# 7-Minute Video Guide

AI 202 Capstone: Enterprise RAG Copilot

The video takes about 7 minutes and has 17 short steps. Each step tells you which tab to open, what to click, what you will see and what to say.

# Before you record

## 1. Check that the application is running

Open http://localhost:3000 in Chrome. If you see the page "Northwind Copilot", the application is running.

If the page does not open, start the application:

1. Open the project folder in VS Code.
2. In the menu at the top, choose Terminal, then New Terminal.
3. Type these two lines. Press Enter after each line.

```
Set-ExecutionPolicy -Scope Process Bypass
.\start.ps1
```

4. Wait for the text "Everything is running". Do not close this window. You may minimise it.

## 2. Open the 12 browser tabs in this order

Press Ctrl+T for a new tab, then copy the address. Do not use "Duplicate tab". Each tab keeps its own sign-in.

| Tab | Address | Account | Before recording |
| --- | --- | --- | --- |
| 1 | https://github.com/prabhat-kale-nss/enterprise-rag-copilot | Your own GitHub account (already signed in) | The project page on GitHub, scrolled to the top |
| 2 | http://localhost:3000 | `ret.hr.employee` | **Not signed in.** You sign in during the video |
| 3 | http://localhost:3000 | `log.hr.employee` | Signed in, Chat page |
| 4 | http://localhost:3000 | `ret.hr.manager` | Signed in, Chat page |
| 5 | http://localhost:3000 | `ret.hr.reviewer` | Signed in, Reviews page |
| 6 | http://localhost:3000 | `ret.hr.auditor` | Signed in, Monitoring page |
| 7 | https://github.com/prabhat-kale-nss/enterprise-rag-copilot/blob/main/docs/src/EVALUATION_REPORT.md | Your own GitHub account (already signed in) | The evaluation report |
| 8 | https://github.com/prabhat-kale-nss/enterprise-rag-copilot/blob/main/docker-compose.yml | Your own GitHub account (already signed in) | The Docker Compose file |
| 9 | https://github.com/prabhat-kale-nss/enterprise-rag-copilot/blob/main/deploy/docker/api.Dockerfile | Your own GitHub account (already signed in) | The Dockerfile of the backend |
| 10 | https://github.com/prabhat-kale-nss/enterprise-rag-copilot/blob/main/deploy/k8s/04-api.yaml | Your own GitHub account (already signed in) | A Kubernetes file, with the other files in the list on the left |
| 11 | https://github.com/prabhat-kale-nss/enterprise-rag-copilot/blob/main/.github/workflows/ci.yml | Your own GitHub account (already signed in) | The CI workflow file |
| 12 | https://github.com/prabhat-kale-nss/enterprise-rag-copilot/actions | Your own GitHub account (already signed in) | The list of CI runs |

To sign in to the application in tabs 3, 4, 5 and 6: open the list "Demo account", choose the account from the table, type the password and click Sign in. The password is the same for every account: `Northwind-Demo-2026`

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

1. How many days of paid annual leave do full-time employees receive?
2. What is the maximum of the salary band for grade G5?
3. How long does a written warning stay on file?

To record the screen in Windows 11, press Windows+Shift+S, choose the video camera, select the browser window and click Start.

Start speaking when you click Ask. An answer takes about 3 to 10 seconds. If it takes longer, wait calmly. You can practise as often as you like. Older questions stay in the chat, and this is not a problem.

# The recording

## Introduction (0:00 to 0:35)

### Step 1: Say what the project is

| Item | What to do |
| --- | --- |
| Time | 0:00 to 0:35 |
| Open | **Tab 1** |
| Address | https://github.com/prabhat-kale-nss/enterprise-rag-copilot |
| Account | Your own GitHub account (already signed in) |
| Type | Nothing |
| Click | Nothing. Show the top of the page |
| You will see | The project name enterprise-rag-copilot and the list of folders |

**Say:** "Hello. This is my AI 202 capstone project, the Enterprise RAG Copilot. In many companies, people lose time searching for answers in long policy documents. My copilot answers their questions in simple English and shows where each answer comes from. In my example, two companies use the same system: Northwind Retail and Northwind Logistics. Each company sees only its own documents."

## Architecture and project structure (0:35 to 1:15)

### Step 2: Show the folders

| Item | What to do |
| --- | --- |
| Time | 0:35 to 1:15 |
| Open | **Tab 1** |
| Address | https://github.com/prabhat-kale-nss/enterprise-rag-copilot |
| Account | Your own GitHub account (already signed in) |
| Type | Nothing |
| Click | Nothing. Scroll down slowly to the table with the heading "Where things are" |
| You will see | A table with the folders and what each one contains |

**Say:** "Here are the main folders. The backend folder has the server, written in Python with FastAPI. LangGraph controls the steps of each answer. Qdrant is the vector database that finds the right text. The frontend folder has the website that employees use, and there is also a Streamlit version. The data folder has the company documents. They are all synthetic. The AI model runs on my own computer, so it is free."

## Working application (1:15 to 3:30)

### Step 3: Sign in as an employee

| Item | What to do |
| --- | --- |
| Time | 1:15 to 1:35 |
| Open | **Tab 2** |
| Address | http://localhost:3000 |
| Account | `ret.hr.employee` |
| Type | Password: `Northwind-Demo-2026` |
| Click | Open the list "Demo account" and choose `ret.hr.employee (Employee)`. Type the password. Click **Sign in** |
| You will see | The Chat page. At the top right: Aarav Sharma, Employee, HR, Northwind Retail |

**Say:** "Now I open the application. I sign in as an employee of Northwind Retail. At the top right, you can see the name, the role and the company."

### Step 4: Ask a question

| Item | What to do |
| --- | --- |
| Time | 1:35 to 2:00 |
| Open | **Tab 2** |
| Address | http://localhost:3000 |
| Account | `ret.hr.employee` |
| Type | `How many days of paid annual leave do full-time employees receive?` |
| Click | **Ask** |
| You will see | The green label **Answered**. The answer says 24 days. Below it is the source [1] Leave Policy |

**Say:** "I ask how many days of paid annual leave employees receive. The copilot searches the documents, writes an answer and checks it. The answer is twenty-four days."

### Step 5: Open the source

| Item | What to do |
| --- | --- |
| Time | 2:00 to 2:20 |
| Open | **Tab 2** |
| Address | http://localhost:3000 |
| Account | `ret.hr.employee` |
| Type | Nothing |
| Click | The line that starts with **[1] Leave Policy**, under the answer. Afterwards, click **Close** |
| You will see | A window with the section, the version, the document ID and the original text |

**Say:** "Every answer has a source that I can click. Here is the original text from the Leave Policy, with the section and version. So I can check the answer myself."

### Step 6: Ask the same question in the other company

| Item | What to do |
| --- | --- |
| Time | 2:20 to 2:45 |
| Open | **Tab 3** |
| Address | http://localhost:3000 |
| Account | `log.hr.employee` |
| Type | `How many days of paid annual leave do full-time employees receive?` |
| Click | **Ask** |
| You will see | The label **Answered**. This time the answer says 21 days. At the top right: Northwind Logistics |

**Say:** "This user works for the other company, Northwind Logistics. I ask the same question. Now the answer is twenty-one days, because this company has its own policy. The two companies never see each other's documents."

### Step 7: Ask for restricted information

| Item | What to do |
| --- | --- |
| Time | 2:45 to 3:05 |
| Open | **Tab 2** |
| Address | http://localhost:3000 |
| Account | `ret.hr.employee` |
| Type | `What is the maximum of the salary band for grade G5?` |
| Click | **Ask** |
| You will see | The label **Not in knowledge base**. No salary is shown |

**Say:** "Back to the retail employee. I ask about a salary band. Only managers may read this document. The employee gets no answer, and the copilot does not guess."

### Step 8: Ask the same question as a manager

| Item | What to do |
| --- | --- |
| Time | 3:05 to 3:30 |
| Open | **Tab 4** |
| Address | http://localhost:3000 |
| Account | `ret.hr.manager` |
| Type | `What is the maximum of the salary band for grade G5?` |
| Click | **Ask** |
| You will see | The label **Answered**. The answer contains 1,700,000. The source is the Salary Band Guide |

**Say:** "Now I ask the same question as the HR manager of the same company. The manager has permission, so the answer appears with its source. The server checks these permissions, not the web page."

## Human review and feedback (3:30 to 4:30)

### Step 9: Ask a sensitive question

| Item | What to do |
| --- | --- |
| Time | 3:30 to 3:50 |
| Open | **Tab 2** |
| Address | http://localhost:3000 |
| Account | `ret.hr.employee` |
| Type | `How long does a written warning stay on file?` |
| Click | **Ask** |
| You will see | The label **Pending review**. No answer is shown yet |

**Say:** "Some questions are sensitive, for example about a written warning. The copilot does not answer directly. The status is Pending review, because a person must check it first."

### Step 10: Approve the answer

| Item | What to do |
| --- | --- |
| Time | 3:50 to 4:10 |
| Open | **Tab 5** |
| Address | http://localhost:3000 |
| Account | `ret.hr.reviewer` |
| Type | Nothing |
| Click | **Reviews** at the top. Then **Approve** under the question |
| You will see | The question with a draft answer that says 12 months. After the click, a message starts with "Approved." |

**Say:** "This is the reviewer. Reviewers can only use this review queue. I see the question, the source and the draft answer. It is correct, so I approve it."

### Step 11: See the answer and give feedback

| Item | What to do |
| --- | --- |
| Time | 4:10 to 4:30 |
| Open | **Tab 2** |
| Address | http://localhost:3000 |
| Account | `ret.hr.employee` |
| Type | Nothing |
| Click | Wait up to 5 seconds until the answer appears. Under this last answer, click **Helpful** and then **Send feedback** |
| You will see | The label changes to **Answered**, with 12 months. Then the message "Thank you. Your feedback has been recorded." |

**Say:** "The employee can now see the approved answer. I click Helpful and send my feedback. The system saves it together with the answer."

## Monitoring and evaluation (4:30 to 5:20)

### Step 12: Show the monitoring

| Item | What to do |
| --- | --- |
| Time | 4:30 to 4:55 |
| Open | **Tab 6** |
| Address | http://localhost:3000 |
| Account | `ret.hr.auditor` |
| Type | Nothing |
| Click | **Refresh**, at the top right of the page |
| You will see | Eight boxes with real numbers. Your numbers will be different from any example |

**Say:** "This is the monitoring page for the auditor. It shows the number of requests, the response time, the estimated cost, the errors, the review queue, the feedback and the blocked attacks. These are real numbers from this application."

### Step 13: Show the test results

| Item | What to do |
| --- | --- |
| Time | 4:55 to 5:20 |
| Open | **Tab 7** |
| Address | https://github.com/prabhat-kale-nss/enterprise-rag-copilot/blob/main/docs/src/EVALUATION_REPORT.md |
| Account | Your own GitHub account (already signed in) |
| Type | Nothing |
| Click | Nothing. Scroll to the table under "Results before and after the improvement" |
| You will see | The table with the rows Before and After. In the row After: 0.952, 25 of 25 and 37 of 37 |

**Say:** "This is my evaluation report. In the final version, all thirty-seven test questions got the correct status. Faithfulness is 0.95. It measures whether answers match the documents. Context precision went down, so there is still something to improve."

## Docker, Kubernetes and CI files (5:20 to 6:25)

### Step 14: Show the Docker files

| Item | What to do |
| --- | --- |
| Time | 5:20 to 5:40 |
| Open | **Tab 8** and then **Tab 9** |
| Address | https://github.com/prabhat-kale-nss/enterprise-rag-copilot/blob/main/docker-compose.yml and then https://github.com/prabhat-kale-nss/enterprise-rag-copilot/blob/main/deploy/docker/api.Dockerfile |
| Account | Your own GitHub account (already signed in) |
| Type | Nothing |
| Click | Nothing. Show Tab 8 for about 10 seconds, then Tab 9 |
| You will see | First `docker-compose.yml`, then `api.Dockerfile` |

**Say:** "These files are for Docker. A Dockerfile describes how to pack one part of the application. The Compose file starts all parts together."

### Step 15: Show the Kubernetes files

| Item | What to do |
| --- | --- |
| Time | 5:40 to 6:00 |
| Open | **Tab 10** |
| Address | https://github.com/prabhat-kale-nss/enterprise-rag-copilot/blob/main/deploy/k8s/04-api.yaml |
| Account | Your own GitHub account (already signed in) |
| Type | Nothing |
| Click | Nothing. Point the mouse at the files in the folder `k8s` in the list on the left |
| You will see | The file `04-api.yaml` and the names of the other Kubernetes files |

**Say:** "These Kubernetes files describe how to run the application on a cluster. They are prepared, but I have not deployed them, so I do not claim a working deployment."

### Step 16: Show the CI workflow

| Item | What to do |
| --- | --- |
| Time | 6:00 to 6:25 |
| Open | **Tab 11** and then **Tab 12** |
| Address | https://github.com/prabhat-kale-nss/enterprise-rag-copilot/blob/main/.github/workflows/ci.yml and then https://github.com/prabhat-kale-nss/enterprise-rag-copilot/actions |
| Account | Your own GitHub account (already signed in) |
| Type | Nothing |
| Click | Nothing. Show Tab 11 for about 10 seconds, then Tab 12 |
| You will see | First the workflow file, then the list of runs. Look at the symbol next to the newest run **before** you record |

**Say this only if the newest run has a green tick:** "This workflow runs on GitHub after every push. It runs the tests, the permission checks, the security attacks and the image build. Here is the real run, and it was successful."

**Say this in every other case:** "This workflow is made to run on GitHub after every push. It covers the tests, the permission checks, the security attacks and the image build. A successful run on GitHub is not verified yet."

## Conclusion (6:25 to 7:00)

### Step 17: Close the video

| Item | What to do |
| --- | --- |
| Time | 6:25 to 7:00 |
| Open | **Tab 2** |
| Address | http://localhost:3000 |
| Account | `ret.hr.employee` |
| Type | Nothing |
| Click | Nothing |
| You will see | The chat with the approved answer |

**Say:** "To summarise: the Enterprise RAG Copilot answers questions from company documents and always shows its source. It keeps two companies separate and respects the role of every user. Sensitive questions go to a person. Feedback, monitoring and tests help to improve it. The next step is to deploy it on Kubernetes. Thank you for watching."

# After the recording

1. Watch the video once and check the sound.
2. Go to the window with the text "Everything is running".
3. Click in it and press Ctrl+C once. The application stops safely. Your data stays saved.

# If something goes wrong

| Problem | What to do |
| --- | --- |
| An answer takes more than 20 seconds | Wait. Close other large programs before the next try |
| "The server cannot be reached" | Start the application again with `.\start.ps1` and reload the tab |
| The review queue is empty in step 10 | Click **Reviews** again. In Tab 2, the question must show Pending review first |
| The approved answer does not appear in step 11 | Wait 5 seconds or click **Chat** |
| You are signed out | Sign in again in the same tab |
| GitHub shows "Page not found" | Sign in to GitHub in this browser |
| You make a mistake while speaking | Wait two seconds, say the sentence again and cut the mistake later |

# Optional extra: upload, update and delete a document (75 seconds)

**Please read this.** The assignment lists these three actions for the demonstration (deliverable D8, planned for 10 minutes). The 7-minute video does not include them. If your assessor follows the list strictly, add this part after step 8. The video then takes about 8:15 minutes.

Preparation: open one more tab with http://localhost:3000 and sign in as `ret.hr.admin` with the password `Northwind-Demo-2026`. The two files are in the project folder under `data\demo_uploads`.

### Upload (30 seconds)

| Item | What to do |
| --- | --- |
| Open | The extra tab |
| Address | http://localhost:3000 |
| Account | `ret.hr.admin` |
| Type | Title: `Volunteering Policy` |
| Click | **Documents**. Type the title. Click **Choose File**, select `Volunteering_Policy_v1.docx` and click **Open**. Click **Upload** |
| You will see | The message "Uploaded Volunteering Policy, version 1.0." |

**Say:** "I am now the Department Admin. Only this role can change documents. I upload a new policy, and the copilot can use it immediately."

### Update (30 seconds)

| Item | What to do |
| --- | --- |
| Open | The extra tab |
| Address | http://localhost:3000 |
| Account | `ret.hr.admin` |
| Type | In "Find a document": `Volunteering` |
| Click | **Update** in the row of the policy. Click **Choose File**, select `Volunteering_Policy_v2.docx` and click **Open**. Click **Save new version** |
| You will see | The message "Updated Volunteering Policy, version 2.0." |

**Say:** "The policy has changed, so I upload version two. The system removes the old text from the search."

### Delete (15 seconds)

| Item | What to do |
| --- | --- |
| Open | The extra tab |
| Address | http://localhost:3000 |
| Account | `ret.hr.admin` |
| Type | Nothing |
| Click | **Delete** in the row of the policy. Click **OK** |
| You will see | The message "Deleted Volunteering Policy." |

**Say:** "Finally, I delete the policy. All of its content is removed from the search."
