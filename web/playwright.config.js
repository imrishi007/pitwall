import {defineConfig} from '@playwright/test';

export default defineConfig({
  testDir:'./tests',workers:1,timeout:45000,
  outputDir:'../output/browser-tests',
  use:{baseURL:'http://127.0.0.1:8765',browserName:'chromium',
    channel:process.platform==='win32'?'msedge':undefined,
    headless:true,viewport:{width:1440,height:1000}},
  webServer:{command:process.platform==='win32'?
    '"../.venv/Scripts/python.exe" -m pitwall.cli serve':
    '../.venv/bin/python -m pitwall.cli serve',
    url:'http://127.0.0.1:8765/health',reuseExistingServer:true,timeout:30000},
});

