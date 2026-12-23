# Putting Substantia online for free with Vercel

You'll create two Vercel projects from this one GitHub repository: first the **API**, then the **website**. Vercel's free Hobby plan is for personal, non-commercial use only.

## 1. The API

1. Go to https://vercel.com/new, sign in with GitHub, and import `ai-corporate-greenwashing-detector`.
2. Name it, for example `substantia-api`. Leave **Root Directory** as it is (the top folder). The framework should show **FastAPI**.
3. Under **Environment Variables**, add:

   | Name | Value |
   | --- | --- |
   | `SEC_USER_AGENT` | Your name and email. The SEC requires it, and it is sent only to them |

4. Click **Deploy**. Copy the address you get, for example `https://substantia-api.vercel.app`.
5. Open that address with `/health` at the end. You should see `"status":"healthy"` and `"environment":"production"`.

## 2. The website

1. Go to https://vercel.com/new again and import the **same** repository.
2. Name it, for example `substantia`.
3. Set **Root Directory** to `frontend`. The framework should show **Next.js**.
4. Under **Environment Variables**, add:

   | Name | Value |
   | --- | --- |
   | `NEXT_PUBLIC_API_BASE_URL` | The API address from step 1, with no slash at the end |

5. Click **Deploy** and copy the website's address.

## 3. Let the website talk to the API

The API already accepts `https://substantia-seven.vercel.app` (`WEBSITE_URL` in `app/utils/config.py`). Only do this step if your website has a different address:

1. In the **API** project, open **Settings > Environment Variables**.
2. Add `CORS_ALLOW_ORIGINS` with the website's address, for example `https://substantia.vercel.app` (no slash at the end).
3. Open **Deployments**, choose the latest one, and click **Redeploy**. Settings only apply to new deployments.

## 4. Check it

- [ ] The website lists Ghanaian companies.
- [ ] One Ghanaian report and one US company can be assessed.
- [ ] The API address with `/docs` at the end says "Not Found".

## If something is wrong

| What you see | What to do |
| --- | --- |
| "Can't reach the analysis server" | The website's address must match `WEBSITE_URL`, or `CORS_ALLOW_ORIGINS` if you set it, exactly. Redeploy the API after changing a setting |
| The website build stops with "Set NEXT_PUBLIC_API_BASE_URL" | Add it to the website project, starting with `https://`, and redeploy |
| US companies fail but Ghana works | Check `SEC_USER_AGENT`. The SEC can also refuse requests from cloud servers |
| A report can't be downloaded | Some company sites block cloud servers. Try the same report on your own computer |
| A very long report stops after 5 minutes | That is the free plan's limit for one request |

After this, every change merged to `master` goes online automatically. To undo a bad release, open **Deployments**, choose the last good one, and select **Instant Rollback**.

## Other hosts

The `Dockerfile` runs the API on any container host, and `render.yaml` sets it up on Render. Set `APP_ENV=production`, `SEC_USER_AGENT` and `CORS_ALLOW_ORIGINS`.
