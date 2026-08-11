# Boilerplate Agent CLI

A Python CLI that:

1. accepts an application specification from a text file or command-line string,
2. copies an existing boilerplate,
3. asks an LLM to produce an ordered dependency-aware task plan,
4. generates code task-by-task and file-by-file,
5. runs boilerplate-defined validation commands,
6. uses a reviewer LLM to repair validation failures,
7. leaves a runnable project plus `.agent-plan.json` and `.agent-report.json`.

## Install

```powershell
py -m pip install openai-agents pydantic
setx OPENAI_API_KEY "YOUR_KEY"
```

Open a new terminal after `setx`, or for the current PowerShell session:

```powershell
$env:OPENAI_API_KEY="YOUR_KEY"
```

## Add metadata to your boilerplate

Put an `agent-template.json` in the root of the template:

```json
{
  "name": "react-vite",
  "important_files": ["package.json", "src/main.tsx", "src/App.tsx"],
  "validation_commands": [
    "npm install",
    "npm run build",
    "npm test -- --run"
  ]
}
```

Use commands appropriate to your boilerplate. The CLI treats templates as trusted inputs and executes only validation commands stored in that metadata file.

## Run from a spec file

```powershell
python boilerplate_builder.py `
  --spec .\app-spec.txt `
  --template .\templates\cars-app `
  --output .\generated\cars-app
```

## Run from a string

```powershell
python boilerplate_builder.py `
  --prompt "Build a searchable car marketplace with favorites and filters." `
  --template .\templates\cars-app `
  --output .\generated\cars-app
```

## Expected workflow

```text
spec
  -> copy boilerplate
  -> inspect current files
  -> structured implementation plan
  -> topological task order
  -> generate/replace files
  -> validation commands
  -> reviewer repair loop
  -> runnable output
```

## Notes

- The script refuses writes outside the generated project.
- It never deletes source files.
- Each implementation task sees the current project, so later files can depend on earlier generated files.
- The output directory must not already exist, preventing accidental overwrites.
- Large/generated directories such as `node_modules`, `.git`, `dist`, and `.venv` are excluded from LLM context.
- For production use, run generated projects in a container/sandbox rather than directly on a sensitive host machine.
