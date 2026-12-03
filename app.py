from flask import Flask, request, redirect, session, jsonify
import os, json, hashlib, time, base64, sqlite3

app = Flask(__name__)
app.secret_key = "ahmad-commerce-secret-123"
os.makedirs('static/uploads', exist_ok=True)

DB = 'ahmad.db'
ADMIN_EMAIL = "admin@ahmad.com"
ADMIN_PASSWORD = "admin123"
ADMIN_NAME = "Ahmad - Owner"

# --- YOUR PAYMENT ---
PAY_ACCOUNT_NAME = "Ahmad Commerce"
PAY_ACCOUNT_NUMBER = "8134023993"
PAY_BANK = "Opay"

def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.execute('''CREATE TABLE IF NOT EXISTS users (login TEXT PRIMARY KEY, fullname TEXT, password TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, price REAL, seller TEXT, cat TEXT, img TEXT, created_at TEXT, sell_type TEXT DEFAULT 'Through Company')''')
    conn.execute('''CREATE TABLE IF NOT EXISTS negotiations (id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER, sender TEXT, message TEXT, created_at TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS global_chat (id INTEGER PRIMARY KEY AUTOINCREMENT, sender TEXT, message TEXT, created_at TEXT)''')
    conn.commit()
    try:
        conn.execute("ALTER TABLE items ADD COLUMN sell_type TEXT DEFAULT 'Through Company'")
        conn.commit()
    except: pass
    if os.path.exists('users.json'):
        try:
            with open('users.json') as f: old = json.load(f)
            for login, v in old.items():
                pw = v.get('password','') if isinstance(v, dict) else v
                fn = v.get('fullname', login) if isinstance(v, dict) else login
                conn.execute("INSERT OR IGNORE INTO users VALUES (?,?,?)", (login.lower(), fn, pw))
            conn.commit(); os.rename('users.json','users.json.backup')
        except: pass
    if os.path.exists('items.json'):
        try:
            with open('items.json') as f: old = json.load(f)
            for it in old:
                conn.execute("INSERT INTO items (name,price,seller,cat,img,created_at,sell_type) VALUES (?,?,?,?,?,?,?)", (it.get('name',''), it.get('price',0), it.get('seller',''), it.get('cat','Other'), it.get('img',''), time.strftime("%Y-%m-%d %H:%M"), it.get('sell_type','Through Company')))
            conn.commit(); os.rename('items.json','items.json.backup')
        except: pass
    conn.close()
init_db()

def get_items():
    conn=get_db(); rows=conn.execute("SELECT * FROM items ORDER BY id DESC").fetchall(); conn.close(); return [dict(r) for r in rows]
def get_users():
    conn=get_db(); rows=conn.execute("SELECT * FROM users").fetchall(); conn.close(); return {r['login']: {"fullname":r['fullname'],"login":r['login'],"password":r['password']} for r in rows}
def hash_pw(pw): return hashlib.sha256(pw.encode()).hexdigest()
def is_admin(): return session.get('is_admin')==True
CATEGORIES=["All","Phones","Fashion","Electronics","Home","Cars","Other"]

def ai_answer(q):
    q=q.lower()
    if "sell to" in q or "sell through" in q: return "Two ways: 1) Selling TO Company = you sell directly to Ahmad Commerce. 2) Selling THROUGH Company = you list it, buyer buys from you, you get 70%."
    if "negotiat" in q or "discuss" in q: return "Click Negotiate on any item to chat price. Or use Community Chat bottom-left to chat with everyone."
    if "pay" in q or "opay" in q or "account" in q: return f"Pay to Opay: {PAY_ACCOUNT_NUMBER} - Name: {PAY_ACCOUNT_NAME}. Send receipt to seller after payment."
    if "cart" in q: return "Click Add to Cart on any item. Cart bar shows at bottom. Click View Cart to checkout."
    if "chat" in q: return "Click Community Chat bottom-left. All users can chat and send text messages."
    if "sell" in q: return "Login, click Sell, choose TO or THROUGH Company, add photo with camera."
    if "fee" in q or "30" in q: return "If THROUGH Company: you get 70%, Ahmad gets 30%. If TO Company: Ahmad buys from you directly."
    if "database" in q or "save" in q: return "All saved in ahmad.db + photos in static/uploads. Never deletes until seller deletes."
    if "password" in q: return "Login > Forgot Password, or Menu > Settings > Change Password."
    if "hi" in q or "hello" in q: return "Hello! 👋 Welcome to Ahmad Commerce."
    return "Ask me: How to sell? TO or THROUGH? How to pay Opay? How to negotiate? How to chat? How to use cart?"

# --- CHAT BAR WIDGET (BOTTOM LEFT) ---
def chat_bar_widget():
    can_send = "true" if session.get('user') or is_admin() else "false"
    return f"""
    <button onclick="toggleChatBar()" style='position:fixed;bottom:20px;left:20px;background:#2563eb;color:white;border:none;padding:14px 20px;border-radius:50px;cursor:pointer;font-weight:700;box-shadow:0 4px 15px rgba(0,0,0,0.3);z-index:999;'>💬 Community Chat</button>
    <div id='chatBar' style='display:none;position:fixed;bottom:80px;left:20px;width:340px;max-width:90vw;background:white;border-radius:16px;box-shadow:0 10px 30px rgba(0,0,0,0.25);overflow:hidden;z-index:999;'>
        <div style='background:#2563eb;color:white;padding:14px;font-weight:700;'>💬 Community Chat <span style='float:right;cursor:pointer;' onclick='toggleChatBar()'>✕</span> <a href='/chat' style='color:white;font-size:12px;float:right;margin-right:10px;'>Open Full</a></div>
        <div id='chatBarMsgs' style='height:280px;overflow-y:auto;padding:12px;background:#f8fafc;'><p class='small'>Loading chat...</p></div>
        <div style='display:flex;padding:10px;gap:6px;border-top:1px solid #eee;'><input id='chatBarInput' placeholder='Type message...' style='margin:0;' onkeypress="if(event.key==='Enter')sendChatBar()"><button class='btn btn-blue' onclick='sendChatBar()'>Send</button></div>
        <p class='small' style='padding:0 10px 10px 10px;' id='chatBarNote'></p>
    </div>
    <script>
    let chatOpen = false;
    function toggleChatBar(){{ let b=document.getElementById('chatBar'); chatOpen = b.style.display!=='block'; b.style.display = chatOpen ? 'block' : 'none'; if(chatOpen) loadChatBar(); }}
    async function loadChatBar(){{
        try{{
            let res = await fetch('/chat_api'); let msgs = await res.json();
            let box = document.getElementById('chatBarMsgs');
            if(msgs.length==0) box.innerHTML = "<p class='small'>No messages yet. Say Hello!</p>";
            else box.innerHTML = msgs.map(m => `<div style='margin-bottom:8px;padding:8px;border-radius:10px;background:${{m.me ? '#dcfce7' : 'white'}};text-align:${{m.me ? 'right' : 'left'}}'><b>${{m.sender}}</b><br>${{m.message}}<div class='small'>${{m.time}}</div></div>`).join('');
            box.scrollTop = box.scrollHeight;
        }}catch(e){{}}
    }}
    async function sendChatBar(){{
        let input = document.getElementById('chatBarInput'); let msg = input.value.trim(); if(!msg) return;
        if({can_send} === false){{ document.getElementById('chatBarNote').innerHTML = "Please <a href='/login'>Login</a> to send message."; return; }}
        input.value = '';
        await fetch('/chat_send', {{method:'POST', headers:{{'Content-Type':'application/json'}}, body: JSON.stringify({{message: msg}})}});
        loadChatBar();
    }}
    setInterval(()=>{{ if(chatOpen) loadChatBar(); }}, 3000);
    </script>
    """

def ai_widget():
    return """
    <button id='ai-btn' onclick="document.getElementById('ai-box').style.display = document.getElementById('ai-box').style.display=='block' ? 'none' : 'block'">🤖 Ask AI Helper</button>
    <div id='ai-box'><div style='background:#0f172a;color:white;padding:14px;font-weight:700;'>🤖 Ahmad AI Helper <span style='float:right;cursor:pointer;' onclick="document.getElementById('ai-box').style.display='none'">✕</span></div>
    <div id='ai-msgs'><div class='ai-msg ai-bot'>Hi! Ask me anything about Ahmad Commerce.</div></div>
    <div id='ai-input'><input id='q' placeholder='Ask anything...' onkeypress="if(event.key==='Enter')sendAI()"><button class='btn' onclick='sendAI()'>Send</button></div></div>
    <script>async function sendAI(){let q=document.getElementById('q').value; if(!q) return; let box=document.getElementById('ai-msgs'); box.innerHTML+=`<div class='ai-msg ai-user'>${q}</div>`; document.getElementById('q').value=''; let res=await fetch('/ai',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({q})}); let data=await res.json(); box.innerHTML+=`<div class='ai-msg ai-bot'>${data.answer}</div>`; box.scrollTop=box.scrollHeight;}</script>
    """ + chat_bar_widget()

def style():
    if is_admin(): auth_btn=f"<span style='color:white;'>Hi, <b>{ADMIN_NAME} 👑</b></span> <a href='/admin' style='color:#4ade80;text-decoration:none;font-weight:700;'>📊 Admin</a> <a href='/admin/logout' style='color:#fca5a5;text-decoration:none;font-weight:700;'>Admin Logout</a>"
    elif session.get('user'): auth_btn=f"<span style='color:white;'>Hi, <b>{session.get('fullname')}</b></span> <a href='/logout' style='color:#fca5a5;text-decoration:none;font-weight:700;'>Logout</a>"
    else: auth_btn="<a href='/login' style='color:white;text-decoration:none;font-weight:700;'>Login</a> <a href='/register' class='btn' style='margin-left:10px;'>Register</a>"
    cart_count = len(session.get('cart', []))
    return f"""
    <style>
        *{{margin:0;padding:0;box-sizing:border-box;font-family:'Segoe UI',Arial,sans-serif}}
        body{{background:#f2f4f7}} .topbar{{background:#0f172a;color:white;padding:16px 24px;display:flex;justify-content:space-between;align-items:center;position:sticky;top:0;z-index:100}}
        .logo{{font-size:22px;font-weight:800}} .logo span{{color:#22c55e}}
        .btn{{background:#22c55e;color:white;padding:10px 18px;border-radius:8px;text-decoration:none;font-weight:700;border:none;cursor:pointer;display:inline-block}}
        .btn-red{{background:#ef4444}} .btn-dark{{background:#0f172a}} .btn-blue{{background:#2563eb}} .btn-orange{{background:#f97316}} .container{{max-width:1000px;margin:0 auto;padding:20px}}
        .hero{{background:white;border-radius:16px;padding:28px;margin-bottom:20px;box-shadow:0 2px 10px rgba(0,0,0,0.06)}}
        .cat-bar{{display:flex;gap:8px;flex-wrap:wrap;margin:16px 0}} .cat{{padding:8px 16px;background:white;border-radius:20px;text-decoration:none;color:#111;border:1px solid #ddd;font-weight:600;font-size:14px}} .cat.active{{background:#0f172a;color:white}}
        .grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:16px}}
        .card{{background:white;border-radius:16px;overflow:hidden;box-shadow:0 2px 10px rgba(0,0,0,0.06)}} .card img{{width:100%;height:200px;object-fit:cover}} .card-emoji{{font-size:60px;text-align:center;padding:30px;background:#f8fafc}}
        .card-body{{padding:16px}} .price{{font-size:22px;font-weight:800;margin:8px 0}} .small{{color:#64748b;font-size:13px}} .split{{background:#f8fafc;padding:10px;border-radius:8px;margin:10px 0;font-size:13px}}
        .cat-tag{{background:#e0e7ff;color:#3730a3;padding:3px 8px;border-radius:12px;font-size:12px;font-weight:700}} .type-tag{{padding:3px 8px;border-radius:12px;font-size:12px;font-weight:700}} .type-to{{background:#dcfce7;color:#166534}} .type-through{{background:#fef9c3;color:#854d0e}}
        input,select,textarea{{width:100%;padding:12px;margin:8px 0 14px 0;border:1px solid #ddd;border-radius:8px}} label{{font-weight:600;font-size:14px}} .form-box{{background:white;max-width:520px;margin:30px auto;padding:28px;border-radius:16px}}
        .flex{{display:flex;gap:8px}} .flex a{{flex:1;text-align:center}} .error{{background:#fee2e2;color:#991b1b;padding:10px;border-radius:8px;margin-bottom:12px}} .success{{background:#dcfce7;color:#166534;padding:10px;border-radius:8px;margin-bottom:12px}}
        .link{{color:#2563eb;text-decoration:none;font-weight:600;font-size:14px}}
        #ai-btn{{position:fixed;bottom:20px;right:20px;background:#0f172a;color:white;border:none;padding:14px 20px;border-radius:50px;cursor:pointer;font-weight:700;z-index:999}}
        #ai-box{{display:none;position:fixed;bottom:80px;right:20px;width:340px;max-width:90vw;background:white;border-radius:16px;box-shadow:0 10px 30px rgba(0,0,0,0.25);overflow:hidden;z-index:999}}
        #ai-msgs{{height:300px;overflow-y:auto;padding:14px}} .ai-msg{{margin-bottom:10px;padding:10px;border-radius:10px;font-size:14px}} .ai-user{{background:#dcfce7;text-align:right}} .ai-bot{{background:#f1f5f9}}
        #ai-input{{display:flex;padding:10px;gap:6px;border-top:1px solid #eee}} #ai-input input{{margin:0}}
        .stat{{background:white;padding:20px;border-radius:16px;box-shadow:0 2px 10px rgba(0,0,0,0.06)}} .stat h3{{font-size:28px}} .stat p{{color:#64748b}}
        table{{width:100%;border-collapse:collapse;background:white;border-radius:12px;overflow:hidden}} th,td{{padding:12px;text-align:left;border-bottom:1px solid #eee;font-size:14px}} th{{background:#0f172a;color:white}}
        video,#previewImg{{width:100%;border-radius:12px;background:#000}} .pay-box{{background:#fef3c7;border:2px dashed #f59e0b;padding:16px;border-radius:12px;margin:14px 0}}
        .chat-box{{height:320px;overflow-y:auto;background:#f8fafc;padding:14px;border-radius:12px;margin-bottom:12px}} .chat-msg{{margin-bottom:10px;padding:10px;border-radius:10px;max-width:85%}} .chat-me{{background:#dcfce7;margin-left:auto;text-align:right}} .chat-other{{background:white}}
        .radio-box{{display:flex;gap:10px}} .radio-box label{{flex:1;background:#f8fafc;padding:12px;border-radius:10px;text-align:center;cursor:pointer;border:2px solid #eee}} .radio-box input{{width:auto}}
        .menu-btn{{font-size:26px;background:none;border:none;color:white;cursor:pointer;padding:4px 10px}}
        #sideMenu{{display:none;position:fixed;top:0;left:0;width:280px;max-width:85vw;height:100%;background:white;z-index:1000;box-shadow:5px 0 20px rgba(0,0,0,0.3);overflow-y:auto}}
        #menuOverlay{{display:none;position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.5);z-index:999}}
        .menu-head{{background:#0f172a;color:white;padding:20px}} .menu-head b{{font-size:20px}} .menu-head span{{color:#22c55e}}
        .menu-item{{display:block;padding:14px 20px;text-decoration:none;color:#111;border-bottom:1px solid #eee;font-weight:600}}
        .menu-item:hover{{background:#f1f5f9}} .menu-item small{{display:block;color:#64748b;font-weight:400;font-size:12px}}
        .menu-section{{padding:10px 20px 4px 20px;font-size:12px;font-weight:800;color:#64748b;letter-spacing:1px}}
    </style>
    <div id='menuOverlay' onclick='toggleMenu()'></div>
    <div id='sideMenu'>
        <div class='menu-head'><b>AHMAD <span>COMMERCE</span></b><br><small style='color:#cbd5e1;'>Buy & Sell Anything in Nigeria</small><br><br><span style='float:right;cursor:pointer;font-size:20px;' onclick='toggleMenu()'>✕</span></div>
        <div class='menu-section'>MENU</div>
        <a href='/' class='menu-item'>🏠 Home<small>See all items</small></a>
        <a href='/sell' class='menu-item'>➕ Sell Item<small>Post with camera</small></a>
        <a href='/cart' class='menu-item'>🛒 My Cart<small>What you added to cart</small></a>
        <a href='/chat' class='menu-item'>💬 Community Chat<small>Chat with all users</small></a>
        <a href='/about' class='menu-item'>ℹ️ About Us<small>What is Ahmad Commerce?</small></a>
        <a href='/why' class='menu-item'>⭐ Why Ahmad Commerce<small>Why use us</small></a>
        <div class='menu-section'>HELP & SUPPORT</div>
        <a href='/help' class='menu-item'>❓ Help & FAQ<small>How to buy, sell, pay, negotiate</small></a>
        <a href='/contact' class='menu-item'>📞 Contact Us<small>Talk to Ahmad Commerce</small></a>
        <div class='menu-section'>ACCOUNT</div>
        <a href='/settings' class='menu-item'>⚙️ Settings<small>Profile, password, account</small></a>
        <a href='/login' class='menu-item'>🔑 Login<small>Login with Email / Phone</small></a>
        <a href='/register' class='menu-item'>📝 Register<small>Create account</small></a>
        <a href='/admin/login' class='menu-item'>🔐 Admin Login<small>Owner only</small></a>
        <div style='padding:16px 20px;'><p class='small'>Pay to Opay: <b>8134023993</b><br>Ahmad Commerce</p></div>
    </div>
    <script>function toggleMenu(){{ let m=document.getElementById('sideMenu'); let o=document.getElementById('menuOverlay'); let open=m.style.display=='block'; m.style.display=open?'none':'block'; o.style.display=open?'none':'block'; }}</script>
    <div class='topbar'>
        <div style='display:flex;align-items:center;gap:6px;'><button class='menu-btn' onclick='toggleMenu()'>☰</button><div class='logo'>AHMAD <span>COMMERCE</span></div></div>
        <div style='display:flex;align-items:center;gap:8px;'><a href='/cart' class='btn' style='background:#f97316;'>🛒 Cart ({cart_count})</a><a href='/sell' class='btn'>+ Sell</a> {auth_btn}</div>
    </div>
    """

@app.route('/ai', methods=['POST'])
def ai():
    data=request.get_json() or {}; return jsonify({"answer": ai_answer(data.get('q',''))})

@app.route('/')
def home():
    items=get_items(); selected=request.args.get('cat','All')
    cat_links="".join([f"<a href='/?cat={c}' class='cat {'active' if c==selected else ''}'>{c}</a>" for c in CATEGORIES])
    cards=""
    for item in items:
        if selected!='All' and item['cat']!=selected: continue
        img_html=f"<img src='/static/uploads/{item['img']}'>" if item['img'] else "<div class='card-emoji'>📦</div>"
        st=item.get('sell_type','Through Company')
        type_html=f"<span class='type-tag {'type-to' if 'To Company' in st else 'type-through'}>{'🏢 TO Company' if 'To Company' in st else '🤝 THROUGH Company'}</span>"
        del_btn=f"<a href='/delete/{item['id']}' class='btn btn-red' onclick=\"return confirm('Delete forever?')\">🗑</a>" if session.get('fullname')==item['seller'] or is_admin() else ""
        cards+=f"""<div class='card'>{img_html}<div class='card-body'>
        <span class='cat-tag'>{item['cat']}</span> {type_html} <b>{item['name']}</b>
        <div class='small'>Seller: {item['seller']} • Verified ✓</div><div class='price'>₦{item['price']}</div>
        <div class='split'>{'Ahmad Commerce will buy from you' if 'To Company' in st else f"Seller gets <b>₦{item['price']*0.70}</b> | Fee 30% <b>₦{item['price']*0.30}</b>"}</div>
        <div class='flex'><a href='/add_to_cart/{item['id']}' class='btn' style='background:#f97316;'>🛒 Add to Cart</a><a href='/buy/{item['id']}' class='btn'>Buy Now</a></div>
        <div class='flex' style='margin-top:6px;'><a href='/negotiate/{item['id']}' class='btn btn-orange'>💬 Negotiate</a>{del_btn}</div></div></div>"""
    if not cards: cards="<p>No items yet.</p>"
    cart_bar=""
    if session.get('cart'):
        conn=get_db(); tot=0; cnt=0
        for cid in session.get('cart',[]):
            r=conn.execute("SELECT price FROM items WHERE id=?", (cid,)).fetchone()
            if r: tot+=r['price']; cnt+=1
        conn.close()
        cart_bar=f"""<div style='position:fixed;bottom:0;left:0;right:0;background:#0f172a;color:white;padding:12px 16px;display:flex;justify-content:space-between;align-items:center;z-index:998;'><span>🛒 <b>{cnt} items</b> • Total: <b>₦{tot:.0f}</b></span><a href='/cart' class='btn' style='background:#f97316;padding:8px 16px;'>View Cart</a></div><div style='height:60px;'></div>"""
    return style()+f"<div class='container'><div class='hero'><h1>Buy & Sell Anything.</h1><p>Sell <b>TO Company</b> or <b>THROUGH Company</b> • Negotiate • Chat • Pay to Opay <b>{PAY_ACCOUNT_NUMBER}</b></p></div><h3>Categories</h3><div class='cat-bar'>{cat_links}</div><div class='grid'>{cards}</div></div>"+cart_bar+ai_widget()

# --- CART ---
@app.route('/add_to_cart/<int:item_id>')
def add_to_cart(item_id):
    cart=session.get('cart',[])
    if item_id not in cart: cart.append(item_id)
    session['cart']=cart
    return redirect('/cart')
@app.route('/cart')
def cart_page():
    cart_ids=session.get('cart',[])
    conn=get_db(); items_in_cart=[]; total=0
    for cid in cart_ids:
        row=conn.execute("SELECT * FROM items WHERE id=?", (cid,)).fetchone()
        if row: d=dict(row); items_in_cart.append(d); total+=d['price']
    conn.close()
    if not items_in_cart:
        rows="<p>Your cart is empty. Go add items!</p><br><a href='/' class='btn'>Shop Now</a>"
    else:
        rows=""
        for it in items_in_cart:
            img=f"<img src='/static/uploads/{it['img']}' style='width:70px;height:70px;object-fit:cover;border-radius:10px;'>" if it['img'] else "📦"
            rows+=f"""<div style='display:flex;gap:12px;align-items:center;background:white;padding:12px;border-radius:12px;margin-bottom:10px;'>{img}<div style='flex:1;'><b>{it['name']}</b><br><span class='small'>{it['seller']} • {it.get('sell_type','')}</span><br><b>₦{it['price']}</b></div><a href='/remove_from_cart/{it['id']}' class='btn btn-red' style='padding:6px 12px;'>✕ Remove</a></div>"""
        rows+=f"""<div style='background:white;padding:16px;border-radius:12px;margin-top:12px;'><h3>Cart Summary</h3><br><p>Total Items: <b>{len(items_in_cart)}</b></p><p>Total Price: <b>₦{total:.0f}</b></p><p class='small'>Sellers get ₦{total*0.70:.0f} | Ahmad gets ₦{total*0.30:.0f}</p></div>
        <div class='pay-box'><b>💳 Pay Now:</b><br>Bank: <b>{PAY_BANK}</b><br>Account: <b style='font-size:24px;'>{PAY_ACCOUNT_NUMBER}</b><br>Name: <b>{PAY_ACCOUNT_NAME}</b></div>
        <div class='flex'><a href='/checkout' class='btn' style='background:#16a34a;'>✅ Checkout - Pay ₦{total:.0f}</a><a href='/clear_cart' class='btn btn-red'>Clear Cart</a></div>"""
    bar=""
    if items_in_cart:
        bar=f"""<div style='position:fixed;bottom:0;left:0;right:0;background:#0f172a;color:white;padding:12px 16px;display:flex;justify-content:space-between;align-items:center;z-index:998;'><span>🛒 <b>{len(items_in_cart)} items</b> • Total: <b>₦{total:.0f}</b></span><a href='/cart' class='btn' style='background:#f97316;padding:8px 16px;'>View Cart</a></div><div style='height:60px;'></div>"""
    return style()+f"<div class='container'><h1>🛒 My Cart</h1><br>{rows}<br><a href='/' class='btn btn-dark'>← Continue Shopping</a></div>"+bar+ai_widget()
@app.route('/remove_from_cart/<int:item_id>')
def remove_from_cart(item_id):
    cart=session.get('cart',[])
    if item_id in cart: cart.remove(item_id)
    session['cart']=cart; return redirect('/cart')
@app.route('/clear_cart')
def clear_cart(): session['cart']=[]; return redirect('/cart')
@app.route('/checkout')
def checkout():
    cart_ids=session.get('cart',[]); conn=get_db(); total=0
    for cid in cart_ids:
        row=conn.execute("SELECT * FROM items WHERE id=?", (cid,)).fetchone()
        if row: total+=dict(row)['price']
    conn.close()
    return style()+f"""<div class='container'><div class='form-box' style='text-align:center;'><h1>✅ Checkout</h1><br><p>You have <b>{len(cart_ids)} items</b></p><h2>Total: ₦{total:.0f}</h2><br>
    <div class='pay-box' style='text-align:left;'><b>💳 Pay to:</b><br><br>Bank: <b>{PAY_BANK}</b><br>Account: <b style='font-size:24px;'>{PAY_ACCOUNT_NUMBER}</b><br>Name: <b>{PAY_ACCOUNT_NAME}</b><br><br><span class='small'>1. Transfer ₦{total:.0f}<br>2. Keep receipt<br>3. Seller confirms</span></div>
    <a href='/cart' class='btn btn-dark'>Back to Cart</a> <a href='/' class='btn'>Continue Shopping</a></div></div>"""+ai_widget()

# --- NEGOTIATION ---
@app.route('/negotiate/<int:item_id>', methods=['GET','POST'])
def negotiate(item_id):
    conn=get_db(); item=conn.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
    if not item: conn.close(); return redirect('/')
    item=dict(item)
    if request.method=='POST':
        if 'user' not in session and not is_admin(): return redirect('/login')
        sender=ADMIN_NAME if is_admin() else session.get('fullname')
        msg=request.form['message'].strip()
        if msg: conn.execute("INSERT INTO negotiations (item_id,sender,message,created_at) VALUES (?,?,?,?)", (item_id, sender, msg, time.strftime("%H:%M")))
        conn.commit(); conn.close(); return redirect(f'/negotiate/{item_id}')
    msgs=conn.execute("SELECT * FROM negotiations WHERE item_id=? ORDER BY id ASC", (item_id,)).fetchall(); conn.close()
    me=ADMIN_NAME if is_admin() else session.get('fullname','')
    chat=""
    for m in msgs:
        cls="chat-me" if m['sender']==me else "chat-other"
        chat+=f"<div class='chat-msg {cls}'><b>{m['sender']}</b><br>{m['message']}<div class='small'>{m['created_at']}</div></div>"
    if not chat: chat="<p class='small'>No messages yet. Start - e.g. 'Can you do ₦80?'</p>"
    img_html=f"<img src='/static/uploads/{item['img']}' style='width:100%;height:180px;object-fit:cover;border-radius:12px;'>" if item['img'] else ""
    login_note="" if session.get('user') or is_admin() else "<p class='small'>You must <a href='/login'>Login</a> to send.</p>"
    return style()+f"""
    <div class='container'><div class='form-box' style='max-width:600px;'><h2>💬 Negotiate Price</h2>{img_html}<br><br>
    <b>{item['name']}</b> • <span class='cat-tag'>{item['cat']}</span> • {item.get('sell_type','')}<br>
    <div class='small'>Seller: {item['seller']}</div><div class='price'>Asking: ₦{item['price']}</div>
    <div class='pay-box'>💳 <b>Payment:</b> {PAY_BANK} - <b style='font-size:20px;'>{PAY_ACCOUNT_NUMBER}</b><br><span class='small'>Name: {PAY_ACCOUNT_NAME} • Pay only after you agree price</span></div>
    <h3>Discussion</h3><div class='chat-box'>{chat}</div>
    <form method='POST'><textarea name='message' placeholder="e.g. Hello, can you do ₦80? I can pay now via Opay..." required></textarea>
    <button class='btn btn-orange' style='width:100%;'>Send Message</button></form>{login_note}<br>
    <div class='flex'><a href='/buy/{item['id']}' class='btn'>Buy Now</a><a href='/' class='btn btn-dark'>Back</a></div></div></div>
    """+ai_widget()

# --- COMMUNITY CHAT ---
@app.route('/chat', methods=['GET','POST'])
def global_chat_page():
    if request.method=='POST':
        if 'user' not in session and not is_admin(): return redirect('/login')
        sender=ADMIN_NAME if is_admin() else session.get('fullname')
        msg=request.form.get('message','').strip()
        if msg:
            conn=get_db(); conn.execute("INSERT INTO global_chat (sender,message,created_at) VALUES (?,?,?)", (sender, msg, time.strftime("%H:%M"))); conn.commit(); conn.close()
        return redirect('/chat')
    conn=get_db(); msgs=conn.execute("SELECT * FROM global_chat ORDER BY id DESC LIMIT 100").fetchall(); conn.close()
    msgs=list(reversed(msgs)); me=ADMIN_NAME if is_admin() else session.get('fullname','')
    chat_html=""
    for m in msgs:
        cls="chat-me" if m['sender']==me else "chat-other"
        chat_html+=f"<div class='chat-msg {cls}'><b>{m['sender']}</b><br>{m['message']}<div class='small'>{m['created_at']}</div></div>"
    if not chat_html: chat_html="<p class='small'>No messages yet. Say Hello! 👋</p>"
    return style()+f"""
    <div class='container'><div class='form-box' style='max-width:600px;'><h2>💬 Community Chat</h2><p class='small'>Chat with all buyers & sellers</p><br>
    <div class='chat-box' style='height:400px;'>{chat_html}</div>
    <form method='POST'><textarea name='message' placeholder='Type message... e.g. Who has iPhone 12?' required></textarea>
    <button class='btn' style='width:100%;'>Send Message 📤</button></form>
    <p class='small' style='margin-top:8px;'>You must login to send.</p><br><a href='/' class='btn btn-dark'>← Back</a></div></div>
    """+ai_widget()
@app.route('/chat_api')
def chat_api():
    conn=get_db(); msgs=conn.execute("SELECT * FROM global_chat ORDER BY id DESC LIMIT 50").fetchall(); conn.close()
    msgs=list(reversed(msgs)); me=ADMIN_NAME if is_admin() else session.get('fullname','')
    return jsonify([{"sender":m['sender'],"message":m['message'],"time":m['created_at'],"me":m['sender']==me} for m in msgs])
@app.route('/chat_send', methods=['POST'])
def chat_send():
    if 'user' not in session and not is_admin(): return jsonify({"error":"login"}),401
    data=request.get_json() or {}; msg=data.get('message','').strip()
    if not msg: return jsonify({"ok":False})
    sender=ADMIN_NAME if is_admin() else session.get('fullname')
    conn=get_db(); conn.execute("INSERT INTO global_chat (sender,message,created_at) VALUES (?,?,?)", (sender, msg, time.strftime("%H:%M"))); conn.commit(); conn.close()
    return jsonify({"ok":True})

# --- MENU PAGES ---
@app.route('/about')
def about():
    return style()+f"""<div class='container'><div class='form-box' style='max-width:650px;'><h1>ℹ️ About Ahmad Commerce</h1><br>
    <p><b>Ahmad Commerce</b> is a marketplace in Nigeria where anyone can buy and sell anything — phones, fashion, electronics, home, cars and more.</p><br>
    <p><b>How it works:</b><br>1. Seller posts item with photo (camera or upload)<br>2. Buyer sees it, can Negotiate price<br>3. Buyer pays to Opay <b>{PAY_ACCOUNT_NUMBER}</b> - {PAY_ACCOUNT_NAME}<br>4. Seller confirms and delivers</p><br>
    <p><b>Two ways:</b><br>🏢 <b>Selling TO Company</b> - Sell directly to Ahmad Commerce.<br>🤝 <b>Selling THROUGH Company</b> - List it, buyer buys from you. You get 70%, we get 30%.</p><br>
    <a href='/' class='btn'>← Back to Shop</a></div></div>"""+ai_widget()
@app.route('/why')
def why():
    return style()+f"""<div class='container'><div class='form-box' style='max-width:650px;'><h1>⭐ Why Ahmad Commerce?</h1><br>
    <p>✅ <b>Easy to sell</b> - Photo with camera, post in 1 minute</p><br>
    <p>✅ <b>Safe Payment</b> - Pay to verified Opay <b>{PAY_ACCOUNT_NUMBER}</b></p><br>
    <p>✅ <b>Negotiate Price</b> - Chat seller, agree price before pay</p><br>
    <p>✅ <b>Community Chat</b> - Chat with all users</p><br>
    <p>✅ <b>Cart</b> - Add items, see total, checkout</p><br>
    <p>✅ <b>Saved Forever</b> - Saved in database until YOU delete</p><br>
    <p>✅ <b>Fair Sharing</b> - Seller 70%, Company 30%</p><br>
    <a href='/sell' class='btn'>Start Selling →</a> <a href='/' class='btn btn-dark'>Shop Now</a></div></div>"""+ai_widget()
@app.route('/help')
def help_page():
    return style()+f"""<div class='container'><div class='form-box' style='max-width:650px;'><h1>❓ Help & FAQ</h1><br>
    <h3>How do I Register?</h3><p class='small'>Click ☰ Menu > Register. Enter Full Name, Email or Phone, Password.</p><br>
    <h3>How do I Sell?</h3><p class='small'>Login > ☰ Menu > Sell Item. Choose TO Company or THROUGH Company. Add photo with camera or upload.</p><br>
    <h3>How do I Buy?</h3><p class='small'>Find item > Add to Cart or Buy Now > Pay to Opay {PAY_ACCOUNT_NUMBER} ({PAY_ACCOUNT_NAME}) > Send receipt in Negotiate chat.</p><br>
    <h3>How do I Negotiate?</h3><p class='small'>Click 💬 Negotiate on any item. Chat price like "Can you do ₦80?"</p><br>
    <h3>How do I Chat?</h3><p class='small'>Click 💬 Community Chat bottom-left. Chat with all users.</p><br>
    <h3>How do I Use Cart?</h3><p class='small'>Click 🛒 Add to Cart. Bottom bar shows total. Click View Cart to checkout.</p><br>
    <h3>I Forgot Password?</h3><p class='small'>Login > Forgot Password > Enter Email/Phone + New Password.</p><br>
    <h3>Will my items delete?</h3><p class='small'>No. Saved in database until YOU press Delete.</p><br>
    <h3>Camera not working?</h3><p class='small'>Allow camera permission, or use Upload from Gallery.</p><br>
    <a href='/contact' class='btn'>Still need help? Contact Us →</a></div></div>"""+ai_widget()
@app.route('/contact')
def contact():
    return style()+f"""<div class='container'><div class='form-box' style='max-width:650px;'><h1>📞 Contact Us</h1><br>
    <p><b>Ahmad Commerce</b></p><p>For orders, payment confirmation, or complaints:</p><br>
    <div class='pay-box'><b>💳 Payment Account:</b><br>Bank: {PAY_BANK}<br>Number: <b>{PAY_ACCOUNT_NUMBER}</b><br>Name: {PAY_ACCOUNT_NAME}</div>
    <p class='small'>Send payment receipt in Negotiate chat of item you bought, so seller can confirm fast.</p><br>
    <a href='/help' class='btn btn-dark'>See Help / FAQ</a> <a href='/' class='btn'>Back to Shop</a></div></div>"""+ai_widget()
@app.route('/settings', methods=['GET','POST'])
def settings():
    if 'user' not in session and not is_admin(): return redirect('/login')
    msg=""
    if request.method=='POST':
        old_pw=request.form.get('old_password',''); new_pw=request.form.get('new_password','')
        if is_admin():
            if old_pw==ADMIN_PASSWORD and len(new_pw)>=4: msg="<div class='success'>Admin: Change ADMIN_PASSWORD in app.py to: "+new_pw+"</div>"
            else: msg="<div class='error'>Wrong old password or new too short.</div>"
        else:
            users=get_users(); login=session['user']
            if login in users and users[login]['password']==hash_pw(old_pw) and len(new_pw)>=4:
                conn=get_db(); conn.execute("UPDATE users SET password=? WHERE login=?", (hash_pw(new_pw), login)); conn.commit(); conn.close()
                msg="<div class='success'>Password changed!</div>"
            else: msg="<div class='error'>Wrong old password or new too short (min 4).</div>"
    name=ADMIN_NAME if is_admin() else session.get('fullname','')
    login_show=ADMIN_EMAIL if is_admin() else session.get('user','')
    my_items=[i for i in get_items() if i['seller']==name]
    return style()+f"""<div class='container'><div class='form-box' style='max-width:600px;'><h1>⚙️ Settings</h1><br>{msg}
    <h3>My Profile</h3><p><b>Full Name:</b> {name}</p><p><b>Email / Phone:</b> {login_show}</p><p><b>My Items:</b> {len(my_items)}</p><br>
    <h3>Change Password</h3><form method='POST'><label>Old Password</label><input name='old_password' type='password' required>
    <label>New Password</label><input name='new_password' type='password' required><button class='btn' style='width:100%;'>Change Password</button></form><br>
    <h3>Account</h3><a href='/forgot' class='link'>Forgot Password? Reset →</a><br><br>
    <a href='/logout' class='btn btn-red'>Logout</a> <a href='/' class='btn btn-dark'>Back</a></div></div>"""+ai_widget()

@app.route('/admin/login', methods=['GET','POST'])
def admin_login():
    msg=""
    if request.method=='POST':
        if request.form['email'].strip().lower()==ADMIN_EMAIL and request.form['password']==ADMIN_PASSWORD:
            session['is_admin']=True; session.pop('user',None); session.pop('fullname',None); return redirect('/admin')
        else: msg="<div class='error'>Wrong Admin Email or Password.</div>"
    return style()+f"""<div class='form-box'><h2>🔐 Admin Login</h2><br>{msg}
    <form method='POST'><label>Admin Email</label><input name='email' required><label>Admin Password</label><input name='password' type='password' required><button class='btn btn-dark' style='width:100%;'>Login as Admin</button></form><br><a href='/' class='link'>← Back</a></div>"""+ai_widget()
@app.route('/admin/logout')
def admin_logout(): session.pop('is_admin',None); return redirect('/')
@app.route('/admin')
def admin():
    if not is_admin(): return redirect('/admin/login')
    items=get_items(); users=get_users(); total=sum(i['price'] for i in items)
    rows="".join([f"<tr><td>{i['name']}</td><td>{i['cat']}</td><td>{i['seller']}</td><td>{i.get('sell_type','')}</td><td>₦{i['price']}</td><td>₦{i['price']*0.30:.0f}</td><td>₦{i['price']*0.70:.0f}</td></tr>" for i in items])
    users_rows="".join([f"<tr><td>{v.get('fullname','')}</td><td>{v.get('login','')}</td><td>User</td></tr>" for k,v in users.items()])
    return style()+f"""
    <div class='container'><h1>📊 Admin Dashboard</h1><p class='small'>Payment: {PAY_BANK} {PAY_ACCOUNT_NUMBER} - {PAY_ACCOUNT_NAME}</p><br>
    <div class='grid' style='grid-template-columns:repeat(auto-fill,minmax(220px,1fr));'>
        <div class='stat'><p>Total Items</p><h3>{len(items)}</h3></div><div class='stat'><p>Total Users</p><h3>{len(users)}</h3></div>
        <div class='stat'><p>Total Cash Flow</p><h3>₦{total:.0f}</h3></div>
        <div class='stat' style='border:2px solid #22c55e;'><p>Your 30% (Through)</p><h3 style='color:#16a34a;'>₦{total*0.30:.0f}</h3></div>
        <div class='stat'><p>Sellers 70%</p><h3>₦{total*0.70:.0f}</h3></div></div><br>
    <h2>💰 Cash Flow</h2><br><table><tr><th>Item</th><th>Category</th><th>Seller</th><th>Sell Type</th><th>Price</th><th>Your 30%</th><th>Seller 70%</th></tr>{rows}</table>
    <br><h2>👥 Users</h2><br><table><tr><th>Full Name</th><th>Email/Phone</th><th>Role</th></tr>{users_rows}</table>
    <br><a href='/' class='btn'>← Back</a> <a href='/admin/logout' class='btn btn-red'>Admin Logout</a></div>"""+ai_widget()

@app.route('/register', methods=['GET','POST'])
def register():
    msg=""
    if request.method=='POST':
        fn=request.form['fullname'].strip(); login=request.form['login'].strip().lower(); pw=request.form['password']; users=get_users()
        if login==ADMIN_EMAIL: msg="<div class='error'>Reserved.</div>"
        elif login in users: msg="<div class='error'>Already registered.</div>"
        elif len(pw)<4: msg="<div class='error'>Password min 4.</div>"
        else: conn=get_db(); conn.execute("INSERT INTO users VALUES (?,?,?)", (login, fn, hash_pw(pw))); conn.commit(); conn.close(); session['user']=login; session['fullname']=fn; session.pop('is_admin',None); return redirect('/')
    return style()+f"""<div class='form-box'><h2>Create Account</h2><br>{msg}
    <form method='POST'><label>Full Name</label><input name='fullname' required><label>Email or Phone</label><input name='login' required><label>Password</label><input name='password' type='password' required><button class='btn' style='width:100%;'>Register</button></form><br><a href='/login' class='link'>Login →</a></div>"""+ai_widget()
@app.route('/login', methods=['GET','POST'])
def login():
    msg=""
    if request.method=='POST':
        login=request.form['login'].strip().lower(); pw=request.form['password']; users=get_users()
        if login in users and users[login]['password']==hash_pw(pw): session['user']=login; session['fullname']=users[login]['fullname']; session.pop('is_admin',None); return redirect('/')
        else: msg="<div class='error'>Wrong Email/Phone or Password.</div>"
    return style()+f"""<div class='form-box'><h2>Welcome Back</h2><br>{msg}
    <form method='POST'><label>Email or Phone</label><input name='login' required><label>Password</label><input name='password' type='password' required><button class='btn' style='width:100%;'>Login</button></form><br><a href='/forgot' class='link'>Forgot Password?</a> • <a href='/register' class='link'>Create Account</a><br><br><p class='small'>Owner? <a href='/admin/login' class='link'>Admin Login →</a></p></div>"""+ai_widget()
@app.route('/forgot', methods=['GET','POST'])
def forgot():
    msg=""
    if request.method=='POST':
        login=request.form['login'].strip().lower(); new_pw=request.form['new_password']; users=get_users()
        if login not in users: msg="<div class='error'>Not found.</div>"
        elif len(new_pw)<4: msg="<div class='error'>Min 4.</div>"
        else: conn=get_db(); conn.execute("UPDATE users SET password=? WHERE login=?", (hash_pw(new_pw), login)); conn.commit(); conn.close(); msg="<div class='success'>Changed! <a href='/login'>Login</a></div>"
    return style()+f"""<div class='form-box'><h2>Forgot Password?</h2><br>{msg}
    <form method='POST'><label>Email or Phone</label><input name='login' required><label>New Password</label><input name='new_password' type='password' required><button class='btn' style='width:100%;'>Reset</button></form><br><a href='/login' class='link'>← Back</a></div>"""+ai_widget()
@app.route('/logout')
def logout(): session.pop('user',None); session.pop('fullname',None); return redirect('/')

@app.route('/sell', methods=['GET','POST'])
def sell():
    if 'user' not in session and not is_admin(): return redirect('/login')
    seller_name=ADMIN_NAME if is_admin() else session.get('fullname')
    if request.method=='POST':
        filename=""; cam=request.form.get('camera_image','')
        if cam and cam.startswith('data:image'):
            try: _, enc=cam.split(',',1); filename=f"{int(time.time())}_camera.jpg"; open(os.path.join('static/uploads',filename),'wb').write(base64.b64decode(enc))
            except: filename=""
        if not filename:
            photo=request.files.get('photo')
            if photo and photo.filename: filename=f"{int(time.time())}_{photo.filename}"; photo.save(os.path.join('static/uploads',filename))
        conn=get_db(); conn.execute("INSERT INTO items (name,price,seller,cat,img,created_at,sell_type) VALUES (?,?,?,?,?,?,?)", (request.form['name'], float(request.form['price']), seller_name, request.form['cat'], filename, time.strftime("%Y-%m-%d %H:%M"), request.form['sell_type'])); conn.commit(); conn.close(); return redirect('/')
    options="".join([f"<option>{c}</option>" for c in CATEGORIES[1:]])
    return style()+f"""
    <div class='form-box'><h2>Sell Your Item</h2><p class='small'>Selling as <b>{seller_name}</b></p><br>
    <form method='POST' enctype='multipart/form-data'>
    <label>Item Name</label><input name='name' required>
    <label>Price (₦)</label><input name='price' type='number' required>
    <label>Category</label><select name='cat'>{options}</select>
    <label>How are you selling?</label>
    <div class='radio-box'>
        <label><input type='radio' name='sell_type' value='To Company' required><br><b>🏢 Selling TO Company</b><br><span class='small'>Sell directly to Ahmad Commerce. We buy from you.</span></label>
        <label><input type='radio' name='sell_type' value='Through Company' checked><br><b>🤝 Selling THROUGH Company</b><br><span class='small'>List it, buyer buys from you. You get 70%, we get 30%.</span></label>
    </div>
    <label>Product Photo:</label>
    <div style='background:#f8fafc;padding:14px;border-radius:12px;'>
        <button type='button' class='btn btn-blue' onclick='openCamera()' style='width:100%;'>📷 Open Camera</button>
        <div id='camBox' style='display:none;margin-top:12px;'><video id='video' autoplay playsinline></video>
        <button type='button' class='btn' onclick='takePhoto()' style='width:100%;margin-top:8px;'>📸 Take Photo</button>
        <button type='button' class='btn btn-red' onclick='closeCamera()' style='width:100%;margin-top:6px;'>Close</button></div>
        <img id='previewImg' style='display:none;margin-top:10px;'><p id='camMsg' class='small'></p>
        <input type='hidden' name='camera_image' id='camera_image'><canvas id='canvas' style='display:none;'></canvas>
        <p class='small' style='margin-top:12px;'>Or Upload:</p><input type='file' name='photo' accept='image/*'>
    </div>
    <button class='btn' style='width:100%;margin-top:16px;'>Post For Sale</button></form><br><a href='/'>← Back</a></div>
    <script>
    let stream=null;
    async function openCamera(){{ try{{ document.getElementById('camBox').style.display='block'; stream=await navigator.mediaDevices.getUserMedia({{video:{{facingMode:'environment'}},audio:false}}); document.getElementById('video').srcObject=stream; }}catch(e){{ alert('Allow camera or use Upload.'); }} }}
    function takePhoto(){{ let v=document.getElementById('video'); let c=document.getElementById('canvas'); c.width=v.videoWidth; c.height=v.videoHeight; c.getContext('2d').drawImage(v,0,0); let d=c.toDataURL('image/jpeg',0.9); document.getElementById('camera_image').value=d; let img=document.getElementById('previewImg'); img.src=d; img.style.display='block'; document.getElementById('camMsg').innerHTML='✅ Captured!'; closeCamera(); }}
    function closeCamera(){{ if(stream){{ stream.getTracks().forEach(t=>t.stop()); stream=null; }} document.getElementById('camBox').style.display='none'; }}
    </script>
    """+ai_widget()

@app.route('/delete/<int:item_id>')
def delete_item(item_id):
    if 'user' not in session and not is_admin(): return redirect('/login')
    conn=get_db(); row=conn.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
    if row and (dict(row)['seller']==session.get('fullname') or is_admin()):
        img=dict(row)['img']; conn.execute("DELETE FROM items WHERE id=?", (item_id,)); conn.execute("DELETE FROM negotiations WHERE item_id=?", (item_id,)); conn.commit()
        if img:
            p=os.path.join('static/uploads',img)
            if os.path.exists(p): os.remove(p)
    conn.close(); return redirect('/')

@app.route('/buy/<int:item_id>')
def buy(item_id):
    conn=get_db(); item=conn.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone(); conn.close()
    if not item: return redirect('/')
    item=dict(item)
    return style()+f"""
    <div class='container'><div class='form-box' style='text-align:center;'><h1>🎉 Order Placed!</h1><br><p>You want <b>{item['name']}</b> - ₦{item['price']}</p>
    <p class='small'>Seller: {item['seller']} • {item.get('sell_type','')}</p>
    <div class='pay-box' style='text-align:left;'><b>💳 Pay Now:</b><br><br>Bank: <b>{PAY_BANK}</b><br>Account Number: <b style='font-size:24px;'>{PAY_ACCOUNT_NUMBER}</b><br>Name: <b>{PAY_ACCOUNT_NAME}</b><br><br><span class='small'>1. Transfer to this Opay<br>2. Send receipt to seller<br>3. Seller confirms</span></div>
    <a href='/negotiate/{item['id']}' class='btn btn-orange'>💬 Negotiate Price First</a> <a href='/' class='btn'>Continue Shopping</a></div></div>
    """+ai_widget()

if __name__=='__main__': app.run(debug=True)