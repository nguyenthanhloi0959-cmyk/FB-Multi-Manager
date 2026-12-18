from core.ai_rewriter import stop_server
from core.database import init_db
from ui.app import FBMultiManagerApp

if __name__ == "__main__":
    init_db()
    app = FBMultiManagerApp()
    try:
        app.mainloop()
    finally:
        stop_server()