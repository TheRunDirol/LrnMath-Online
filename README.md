# LrnMath

LrnMath is a Windows desktop starter application for studying higher mathematics. It uses Python, PySide6, SQLite and SymPy. The project has no source files to preserve in the supplied workspace. The design PDF and screenshots mentioned in the request were not present among the available attachments, so the current dark UI is an original approximation rather than a page-by-page reproduction.

## Windows setup

Install Python 3.11 or newer, then open PowerShell in this folder:

```powershell
python main.py
```

The app creates its SQLite database in the Windows application data directory. Remove that database only if you want to reset local progress. Topic names and order can be edited in `data/subjects.json`.

## AI providers (optional)

The tutor, AI practice, and lesson explanations share the selected provider and model. Configure them in **Settings → AI connection** or in the ignored local `.env` file. Supported choices are Google Gemini's native API, OpenAI / ChatGPT API, DeepSeek, and other services that implement OpenAI-compatible Chat Completions. The compatible providers allow a custom base API URL, model ID, API key, and timeout. API keys are saved separately for each provider. OpenAI API access and billing are separate from a ChatGPT subscription. Gemini keys are available in [Google AI Studio](https://aistudio.google.com/apikey).

## Current functionality

- First-run profile setup (name, pet, study mode), persisted in SQLite.
- All eight requested disciplines and ordered topic lists.
- Topic pages, concise authored lessons for several starter topics, and an interactive practice flow.
- Safe SymPy expression parsing, simplification, differentiation, integration, equivalence checks and point evaluation.
- Stored attempts, errors, topic completion, streak, XP, and searchable/editable personal notes.
- Timed 5-minute exams from the available curated question bank, stored results, configurable five-grade thresholds, and a 24-hour per-discipline retake delay.
- Expert evaluation: three named expert inputs, four editable criterion weights, weighted ranking of three learning alternatives, rule-based recommendations with explanations, and history stored in the existing SQLite database.
- Real-time 2D and 3D plots for supported expressions in Math Lab.
- Keyboard-playable 4×4 Fibonacci merge game targeting 2584; only neighboring Fibonacci values merge.
- Fibonacci sequence and golden-ratio explanation.

XP is awarded once per correct recorded answer and once per topic completion; repeating the completion action does not award XP again. A new database begins with zero learning activity.

## Not implemented yet

This is the first working slice of the larger specification, not a claim that every requested feature is complete. Full theory for every topic, topic-specific visualization and games beyond Fibonacci 2584, the spiral visualization, broader calculators, achievements, study-time tracking, and the live Gemini chat still need implementation. The exam draws from a small curated question bank; more verified questions are needed for full-length assessments in each discipline. The current lesson/activity panels label content gaps instead of presenting fake results or fake AI answers.

## Checks

Run the included checks with:

```powershell
python -m unittest discover -s tests -v
```
