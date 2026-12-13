import {test,expect} from '@playwright/test';
import fs from 'node:fs/promises';

test('real race replay, alternate decision, validation, export and evaluation',async({page})=>{
  const errors=[];page.on('pageerror',error=>errors.push(error.message));
  await page.goto('/');
  await expect(page.locator('.verdict')).toBeVisible();
  await expect(page.locator('.verdict-top')).toContainText('AFTER LAP 35');
  await expect(page.locator('.evidence')).toContainText('677');
  await fs.mkdir('../output/screenshots',{recursive:true});
  await page.screenshot({path:'../output/screenshots/pitwall-desktop.png',fullPage:true});

  await page.locator('#lap').focus();await page.locator('#lap').press('ArrowLeft');
  await expect(page.locator('.draft-notice')).toBeVisible();
  await page.getByRole('button',{name:'Compare strategies'}).click();
  await expect(page.locator('.verdict-top')).toContainText('AFTER LAP 34');
  await expect(page.locator('.draft-notice')).toHaveCount(0);

  await page.locator('#compound').selectOption('MEDIUM');
  await page.getByRole('button',{name:'Compare strategies'}).click();
  await expect(page.getByRole('alert')).toContainText('not sufficiently observed');
  await expect(page.locator('.verdict')).toHaveCount(0);
  await page.locator('#compound').selectOption('SOFT');
  await page.getByRole('button',{name:'Compare strategies'}).click();
  await expect(page.locator('.verdict')).toBeVisible();
  const downloadPromise=page.waitForEvent('download');
  await page.getByRole('button',{name:'Export this comparison'}).click();
  const download=await downloadPromise;
  expect(download.suggestedFilename()).toBe('pitwall-VER-lap34.json');
  const exported=JSON.parse(await fs.readFile(await download.path(),'utf8'));
  expect(exported.request.after_lap).toBe(34);
  expect(exported.evidence.max_training_time_s).toBeLessThanOrEqual(exported.state.cutoff_time_s);

  await page.getByRole('button',{name:'Evaluation',exact:true}).click();
  await expect(page.locator('.evaluation')).toContainText('0.519');
  await expect(page.locator('.evaluation')).toContainText('309 distinct scored laps');
  await page.screenshot({path:'../output/screenshots/pitwall-evaluation.png',fullPage:true});
  await page.getByRole('button',{name:'The method',exact:true}).click();
  await expect(page.locator('.method-grid')).toContainText('Freeze the race clock.');
  expect(errors).toEqual([]);
});

test('mobile replay stays inside the viewport and retains usable controls',async({page})=>{
  await page.setViewportSize({width:390,height:844});
  await page.goto('/');
  await expect(page.locator('.verdict')).toBeVisible();
  await expect(page.locator('#driver')).toBeVisible();
  await fs.mkdir('../output/screenshots',{recursive:true});
  await page.screenshot({path:'../output/screenshots/pitwall-mobile.png',fullPage:true});
  for(const width of [390,320]){
    await page.setViewportSize({width,height:844});
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  }
});
