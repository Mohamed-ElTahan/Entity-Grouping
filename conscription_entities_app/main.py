from pathlib import Path

from core.db_manager import DatabaseManager
from ui.main_window import MainWindow


def main() -> None:
    base_dir = Path(__file__).resolve().parent
    db_path = base_dir / "data" / "rules.db"
    output_dir = base_dir / "output"
    output_dir.mkdir(parents=True, exist_ok=True)

    db_manager = DatabaseManager(db_path=str(db_path))
    app = MainWindow(db_manager=db_manager)
    app.mainloop()


if __name__ == "__main__":
    main()