const API_BASE = 'http://localhost:5000/api';

document.addEventListener('DOMContentLoaded', async () => {
  const loginView = document.getElementById('login-view');
  const dashboardView = document.getElementById('dashboard-view');
  const loginForm = document.getElementById('login-form');
  const addMonitorForm = document.getElementById('add-monitor-form');
  const msgContainer = document.getElementById('message-container');
  const monitorsContainer = document.getElementById('monitors-container');
  const logoutBtn = document.getElementById('logout-btn');
  const targetUrlInput = document.getElementById('target-url');
  const submitBtn = document.getElementById('submit-btn');

  // Helper to show messages
  const showMsg = (msg, isError = false) => {
    msgContainer.textContent = msg;
    msgContainer.style.color = isError ? 'var(--primary)' : 'var(--success)';
    msgContainer.classList.remove('hidden');
    setTimeout(() => msgContainer.classList.add('hidden'), 3000);
  };

  // Helper for API calls with credentials
  const fetchAPI = async (endpoint, options = {}) => {
    try {
      options.credentials = 'include';
      if (!options.headers) options.headers = {};
      options.headers['Content-Type'] = 'application/json';
      
      const res = await fetch(`${API_BASE}${endpoint}`, options);
      const data = await res.json().catch(() => ({}));
      return { status: res.status, data };
    } catch (err) {
      return { status: 500, data: { error: 'Network error. Is server running?' } };
    }
  };

  // Check initial status
  const checkStatus = async () => {
    const { status, data } = await fetchAPI('/status');
    if (status === 200 && data.logged_in) {
      showDashboard();
    } else {
      showLogin();
    }
  };

  const showLogin = () => {
    loginView.classList.remove('hidden');
    dashboardView.classList.add('hidden');
    logoutBtn.classList.add('hidden');
  };

  const showDashboard = async () => {
    loginView.classList.add('hidden');
    dashboardView.classList.remove('hidden');
    logoutBtn.classList.remove('hidden');
    
    // Pre-fill URL if on Amazon/Flipkart
    chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
      if (tabs && tabs[0]) {
        const url = tabs[0].url;
        if (url.includes('amazon.') || url.includes('flipkart.com')) {
          targetUrlInput.value = url;
        }
      }
    });

    loadMonitors();
  };

  const loadMonitors = async () => {
    monitorsContainer.innerHTML = '<p>Loading matrix...</p>';
    const { status, data } = await fetchAPI('/monitors/list');
    
    if (status === 200 && data.monitors) {
      if (data.monitors.length === 0) {
        monitorsContainer.innerHTML = '<p class="subtitle">No active trackers.</p>';
        return;
      }
      
      monitorsContainer.innerHTML = '';
      data.monitors.forEach(m => {
        const div = document.createElement('div');
        div.className = 'monitor-item';
        div.innerHTML = `
          <h4 class="monitor-title">${m.title}</h4>
          <div class="monitor-meta">
            <span>Threshold: ₹${m.threshold}</span>
            <span class="monitor-price">${m.status}</span>
          </div>
        `;
        monitorsContainer.appendChild(div);
      });
    } else {
      monitorsContainer.innerHTML = '<p>Error loading matrix.</p>';
    }
  };

  // Event Listeners
  loginForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const email = document.getElementById('email').value;
    const password = document.getElementById('password').value;
    
    const { status, data } = await fetchAPI('/login', {
      method: 'POST',
      body: JSON.stringify({ email, password })
    });

    if (status === 200 && data.success) {
      showDashboard();
    } else {
      showMsg(data.error || 'Authentication failed', true);
    }
  });

  addMonitorForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const url = targetUrlInput.value;
    const threshold = document.getElementById('target-threshold').value;
    
    submitBtn.textContent = 'Deploying...';
    submitBtn.disabled = true;

    const { status, data } = await fetchAPI('/monitors/start', {
      method: 'POST',
      body: JSON.stringify({ url, threshold })
    });

    submitBtn.textContent = 'Deploy';
    submitBtn.disabled = false;

    if (status === 200 && data.success) {
      showMsg('Tracker deployed successfully!');
      targetUrlInput.value = '';
      document.getElementById('target-threshold').value = '';
      loadMonitors();
    } else {
      showMsg(data.error || 'Failed to deploy tracker', true);
    }
  });

  logoutBtn.addEventListener('click', () => {
    // We don't have an explicit logout API, but we can clear session
    // For now, just reset view
    fetchAPI('/login', { method: 'POST', body: JSON.stringify({}) }); // Invalid login clears session kinda, or we just rely on main app
    showLogin();
  });

  checkStatus();
});
