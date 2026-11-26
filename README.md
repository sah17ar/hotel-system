# Hotel Reservation System (online version)

Same app as `hotel_system`, changed so it can be put on the internet:

- Uses **SQLite** (one file, `hotel.db`), so no SQL Server is needed. The file is created
  automatically with sample data the first time the app starts.
- **Password login**, so only your staff can see and change data.
  Default password is `hotel123`. Change it when you put the app online (see below).
- Works on phones.

## Try it on your laptop
Double-click **run.bat**, then log in with `hotel123`.

To reset to the sample data: stop the app, delete `hotel.db`, start it again.

---

## Put it online for free (PythonAnywhere): about 10 minutes

You get a link like **https://yourname.pythonanywhere.com** that works 24/7
from any phone or computer, even when your laptop is off.

1. **Create a free account** at https://www.pythonanywhere.com (choose "Beginner", free).
   Your username becomes part of the link, so pick a good one (for example `davohotel`).

2. **Upload the app**
   - Go to the **Files** tab and click **Upload a file**. Choose `hotel_system_online.zip`
     (it's on your Desktop).
   - Go to the **Consoles** tab, click **Bash**, and type:
     ```
     unzip hotel_system_online.zip -d hotel
     ```

3. **Create the web app**
   - Go to the **Web** tab, click **Add a new web app**, then **Next**.
   - Choose **Manual configuration** (NOT "Flask"), then the newest **Python 3.x**, then **Next**.

4. **Configure it** (still on the Web tab)
   - **Source code:** `/home/YOURUSERNAME/hotel`
   - **WSGI configuration file:** click the link, delete everything in it, paste the contents of
     `pythonanywhere_wsgi.py`, replace `YOURUSERNAME` and the password, then click **Save**.
   - **Static files:** add URL `/static/` with directory `/home/YOURUSERNAME/hotel/static`

5. Click the big green **Reload** button, then open **https://YOURUSERNAME.pythonanywhere.com** 🎉

Send that link and the password to anyone who should use it.

### Good to know
- **Free accounts:** once every 3 months, log in to PythonAnywhere and click
  **"Run until 3 months from today"** on the Web tab (they email you a reminder first).
  If you don't, the site pauses. Your data is kept.
- **Changing the password:** edit the WSGI file and click **Reload**.
- **Updating the app later:** upload the changed file in the **Files** tab (into `hotel/`)
  and click **Reload**. Never upload `hotel.db` from your laptop, because that would
  replace your live data.
- **Backup:** in the **Files** tab, open `hotel/` and download `hotel.db`.
- **Error page?** On the Web tab, open the **error log** link; it shows what went wrong.
