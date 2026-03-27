"""
BI Executive Agent — CLI entrypoint
Usage:
  Single question:   python main.py "What is our pipeline by stage?"
  Interactive mode:  python main.py
"""
import sys
from dotenv import load_dotenv
from rich.console import Console
from rich.rule import Rule

load_dotenv()

console = Console()


def ask(question: str) -> None:
    from agent.pipeline import run
    console.print(f"\n[bold cyan]Question:[/bold cyan] {question}\n")
    answer = run(question)
    console.print(answer)
    console.print()


def interactive_loop() -> None:
    console.print(Rule("[bold green]BI Executive Agent[/bold green]"))
    console.print("Ask questions about your Monday.com boards.")
    console.print("Commands: [bold]/new[/bold] — start fresh session  |  [bold]exit[/bold] — quit\n")

    # Pre-load data once so first question is fast
    console.print("[dim]Loading and cleaning board data...[/dim]", end="")
    from agent.pipeline import run
    # Trigger a cheap warm-up (data fetch happens inside graph)
    import agent.pipeline as _p
    console.print(" [green]ready.[/green]\n")

    while True:
        try:
            question = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\n[dim]Bye.[/dim]")
            break

        if not question:
            continue

        if question.lower() in ("exit", "quit", "q"):
            console.print("[dim]Bye.[/dim]")
            break

        if question.lower() == "/new":
            thread_id = _p.new_session()
            console.print(f"[dim]New session started (thread {thread_id[:8]}…). Data will be re-fetched on next question.[/dim]\n")
            continue

        ask(question)


def main() -> None:
    if len(sys.argv) > 1:
        question = " ".join(sys.argv[1:])
        ask(question)
    else:
        interactive_loop()


if __name__ == "__main__":
    main()
