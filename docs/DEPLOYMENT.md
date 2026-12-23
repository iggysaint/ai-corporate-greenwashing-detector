# Putting Substantia online for free

The API runs on **Render** and the website on **Vercel**. Both have free plans that need no card at the time of writing; check their current terms. Vercel's free plan is for non-commercial use only.

Do this after merging to `master`.

## 1. The API on Render

1. Sign in at https://render.com with GitHub.
2. Choose **New > Blueprint** and pick this repository. Render reads `render.yaml`.
3. Fill in the two values it asks for:
   - `SEC_USER_AGENT`: your name and email, for example `Your Name your.email@example.com`
   - `CORS_ALLOW_ORIGINS`: enter `https://example.com` for now. You'll replace it in step 3.
4. Wait for the deploy, then open `https://YOUR-API.onrender.com/health`. It should say `healthy`.

## 2. The website on Vercel

1. Sign in at https://vercel.com with GitHub and choose **Add New > Project**. Pick this repository.
2. Set **Root Directory** to `frontend`.
3. Add the environment variable `NEXT_PUBLIC_API_BASE_URL` with your Render address, for example `https://YOUR-API.onrender.com` (no slash at the end).
4. Deploy, and note the website's address.

The build stops with a clear message if the API address is missing.

## 3. Connect them

In Render, open the service's **Environment** page, set `CORS_ALLOW_ORIGINS` to the website's address (for example `https://substantia.vercel.app`), and save. Render restarts the API.

## 4. Check it

- [ ] The website opens and lists Ghanaian companies.
- [ ] One US company and one Ghanaian report can be assessed.
- [ ] `https://YOUR-API.onrender.com/docs` says "Not Found".

## What to expect on free plans

- **Slow first visit.** Render puts an idle free service to sleep, and waking takes about a minute. The website says so while it waits.
- **Limited memory.** Very large PDFs can exceed the free plan's 512 MB and restart the service. Only one analysis runs at a time.
- **Shared limits.** All visitors reach the API through Render's proxy, so they share one allowance. To give each visitor their own, set `TRUSTED_PROXY_HOPS` to the number of proxies that add to `X-Forwarded-For`. Confirm that number with Render first: a wrong value either changes nothing or lets visitors dodge the limits.

## Undo

In Render or Vercel, open the service's list of deploys and choose the last good one to roll back.
