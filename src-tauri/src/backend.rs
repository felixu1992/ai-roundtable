use std::path::PathBuf;
use std::sync::Arc;
use tokio::process::{Child, Command as TokioCommand};
use tokio::time::{sleep, Duration};

pub struct PythonBackend {
    port: u16,
    child: Arc<tokio::sync::Mutex<Option<Child>>>,
}

impl PythonBackend {
    pub async fn start(port: u16) -> Self {
        let child = Self::spawn_server(port).await;

        let backend = Self {
            port,
            child: Arc::new(tokio::sync::Mutex::new(Some(child))),
        };

        // Wait for health check
        backend.wait_until_ready().await;

        backend
    }

    async fn spawn_server(port: u16) -> Child {
        // Resolve project root: src-tauri/ -> parent directory
        let project_root = std::env::current_dir()
            .unwrap_or_else(|_| PathBuf::from("."))
            .parent()
            .map(|p| p.to_path_buf())
            .unwrap_or_else(|| PathBuf::from(".."));

        let child = TokioCommand::new("python3")
            .args(["-m", "coordinator.server", "--port", &port.to_string()])
            .current_dir(&project_root)
            .spawn()
            .expect("Failed to start Python backend");

        println!("Python backend started on port {} (cwd: {:?})", port, project_root);
        child
    }

    async fn wait_until_ready(&self) {
        let client = reqwest::Client::new();
        let url = format!("http://127.0.0.1:{}/api/health", self.port);

        for _ in 0..30 {
            sleep(Duration::from_millis(500)).await;
            if let Ok(_) = client.get(&url).send().await {
                println!("Backend is ready");
                return;
            }
        }
        eprintln!("Warning: Backend health check timed out");
    }
}

impl Drop for PythonBackend {
    fn drop(&mut self) {
        // Kill Python process on drop
        if let Ok(mut child) = self.child.try_lock() {
            if let Some(ref mut proc) = *child {
                let _ = proc.kill();
                println!("Python backend stopped");
            }
        }
    }
}
