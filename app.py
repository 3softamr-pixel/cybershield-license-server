from flask import Flask, request, jsonify
from flask_cors import CORS
import hashlib
import json
from datetime import datetime, timedelta
import sqlite3
import os
import logging

# إعداد التسجيل
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

class LicenseManager:
    def __init__(self):
        self.setup_database()
        self.create_demo_license()  # إنشاء ترخيص تجريبي تلقائياً
    
    def setup_database(self):
        """إعداد قاعدة البيانات"""
        try:
            conn = sqlite3.connect('licenses.db')
            cursor = conn.cursor()
            
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS licenses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    license_key TEXT UNIQUE,
                    customer_name TEXT,
                    customer_email TEXT,
                    hardware_id TEXT,
                    created_date TEXT,
                    expiration_date TEXT,
                    max_activations INTEGER DEFAULT 1,
                    current_activations INTEGER DEFAULT 0,
                    is_active BOOLEAN DEFAULT TRUE,
                    product_type TEXT DEFAULT 'premium',
                    version TEXT DEFAULT '2.0.0'
                )
            ''')
            
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS activation_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    license_key TEXT,
                    hardware_id TEXT,
                    action TEXT,
                    timestamp TEXT,
                    ip_address TEXT,
                    details TEXT
                )
            ''')
            
            conn.commit()
            conn.close()
            logger.info("✅ تم إعداد قاعدة البيانات بنجاح")
        except Exception as e:
            logger.error(f"❌ خطأ في إعداد قاعدة البيانات: {e}")
    
    def create_demo_license(self):
        """إنشاء ترخيص تجريبي إذا لم يكن موجوداً"""
        try:
            conn = sqlite3.connect('licenses.db')
            cursor = conn.cursor()
            
            # التحقق إذا كان الترخيص التجريبي موجوداً
            cursor.execute('SELECT * FROM licenses WHERE license_key = ?', ('CS-DEMO-123456',))
            if not cursor.fetchone():
                cursor.execute('''
                    INSERT INTO licenses (
                        license_key, customer_name, customer_email, created_date, 
                        expiration_date, is_active, product_type
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (
                    'CS-DEMO-123456',
                    'عميل تجريبي',
                    'demo@example.com',
                    datetime.now().strftime("%Y-%m-%d"),
                    (datetime.now() + timedelta(days=365)).strftime("%Y-%m-%d"),
                    True,
                    'premium'
                ))
                conn.commit()
                logger.info("✅ تم إنشاء الترخيص التجريبي")
            
            conn.close()
        except Exception as e:
            logger.error(f"❌ خطأ في إنشاء الترخيص التجريبي: {e}")
    
    def validate_license(self, data):
        """التحقق من صحة الترخيص"""
        try:
            license_key = data.get('licenseKey')
            hardware_id = data.get('hardwareId')
            
            if not license_key or not hardware_id:
                return {'valid': False, 'error': 'بيانات غير مكتملة'}
            
            conn = sqlite3.connect('licenses.db')
            cursor = conn.cursor()
            
            cursor.execute(
                'SELECT * FROM licenses WHERE license_key = ? AND is_active = TRUE',
                (license_key,)
            )
            
            license_data = cursor.fetchone()
            
            if not license_data:
                return {'valid': False, 'error': 'الترخيص غير موجود'}
            
            # استخراج بيانات الترخيص
            expiration_date = datetime.strptime(license_data[6], "%Y-%m-%d")
            if datetime.now() > expiration_date:
                cursor.execute(
                    'UPDATE licenses SET is_active = FALSE WHERE license_key = ?',
                    (license_key,)
                )
                conn.commit()
                conn.close()
                return {'valid': False, 'error': 'الترخيص منتهي الصلاحية'}
            
            # التحقق من الهاردوير آي دي
            stored_hardware_id = license_data[4]
            if stored_hardware_id and stored_hardware_id != hardware_id:
                conn.close()
                return {'valid': False, 'error': 'الترخيص غير صالح لهذا الجهاز'}
            
            # تحديث بيانات الترخيص
            if not stored_hardware_id:
                cursor.execute(
                    'UPDATE licenses SET hardware_id = ?, current_activations = current_activations + 1 WHERE license_key = ?',
                    (hardware_id, license_key)
                )
            else:
                cursor.execute(
                    'UPDATE licenses SET current_activations = current_activations + 1 WHERE license_key = ?',
                    (license_key,)
                )
            
            conn.commit()
            conn.close()
            
            return {
                'valid': True,
                'customerName': license_data[2],
                'expirationDate': license_data[6],
                'productType': license_data[10],
                'remainingDays': (expiration_date - datetime.now()).days
            }
            
        except Exception as e:
            logger.error(f"❌ خطأ في التحقق من الترخيص: {e}")
            return {'valid': False, 'error': 'خطأ في الخادم'}

license_manager = LicenseManager()

@app.route('/')
def home():
    """الصفحة الرئيسية"""
    return jsonify({
        "message": "مرحباً بك في سيرفر تراخيص CyberShield",
        "version": "2.0.0",
        "status": "يعمل بنجاح",
        "endpoints": {
            "validate_license": "POST /api/validate",
            "activate_license": "POST /api/activate",
            "health_check": "GET /api/health",
            "create_license": "POST /api/create_license"
        }
    })

@app.route('/api/health', methods=['GET'])
def health_check():
    """فحص حالة السيرفر"""
    return jsonify({
        'status': 'running', 
        'timestamp': datetime.now().isoformat(),
        'service': 'CyberShield License Server'
    })

@app.route('/api/validate', methods=['POST'])
def validate_license():
    """التحقق من الترخيص"""
    try:
        data = request.get_json()
        if not data:
            return jsonify({'valid': False, 'error': 'لم يتم تقديم بيانات'}), 400
        
        result = license_manager.validate_license(data)
        return jsonify(result)
    except Exception as e:
        logger.error(f"❌ خطأ في التحقق من الترخيص: {e}")
        return jsonify({'valid': False, 'error': str(e)}), 500

@app.route('/api/activate', methods=['POST'])
def activate_license():
    """تنشيط الترخيص"""
    try:
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'error': 'لم يتم تقديم بيانات'}), 400
            
        license_key = data.get('licenseKey')
        customer_email = data.get('customerEmail')
        hardware_id = data.get('hardwareId')
        
        if not all([license_key, customer_email, hardware_id]):
            return jsonify({'success': False, 'error': 'بيانات غير مكتملة'}), 400
        
        conn = sqlite3.connect('licenses.db')
        cursor = conn.cursor()
        
        # التحقق إذا الترخيص موجود
        cursor.execute('SELECT * FROM licenses WHERE license_key = ?', (license_key,))
        license_data = cursor.fetchone()
        
        if not license_data:
            conn.close()
            return jsonify({'success': False, 'error': 'الترخيص غير موجود'}), 404
        
        # التحقق إذا كان الترخيص مفعلاً مسبقاً
        stored_hardware_id = license_data[4]
        if stored_hardware_id and stored_hardware_id != hardware_id:
            conn.close()
            return jsonify({
                'success': False, 
                'error': 'الترخيص مفعل already على جهاز آخر'
            })
        
        # تحديث البيانات
        cursor.execute(
            'UPDATE licenses SET hardware_id = ?, customer_email = ?, current_activations = 1 WHERE license_key = ?',
            (hardware_id, customer_email, license_key)
        )
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': 'تم تنشيط الترخيص بنجاح',
            'licenseKey': license_key
        })
        
    except Exception as e:
        logger.error(f"❌ خطأ في تنشيط الترخيص: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/create_license', methods=['POST'])
def create_license():
    """إنشاء ترخيص جديد (للمسؤول)"""
    try:
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'error': 'لم يتم تقديم بيانات'}), 400
        
        # تحقق من الصلاحيات
        admin_key = data.get('adminKey')
        if admin_key != os.environ.get('ADMIN_KEY', 'cybershield2024'):
            return jsonify({'success': False, 'error': 'غير مصرح'}), 401
        
        customer_name = data.get('customerName', 'مستخدم جديد')
        customer_email = data.get('customerEmail', '')
        days_valid = data.get('daysValid', 365)
        product_type = data.get('productType', 'premium')
        
        # إنشاء مفتاح ترخيص فريد
        import secrets
        import string
        
        timestamp = str(int(datetime.now().timestamp()))[-6:]
        random_chars = ''.join(secrets.choice(string.ascii_uppercase + string.digits) 
                             for _ in range(6))
        license_key = f"CS-{timestamp}-{random_chars}"
        
        conn = sqlite3.connect('licenses.db')
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO licenses (
                license_key, customer_name, customer_email, created_date, 
                expiration_date, product_type
            ) VALUES (?, ?, ?, ?, ?, ?)
        ''', (
            license_key,
            customer_name,
            customer_email,
            datetime.now().strftime("%Y-%m-%d"),
            (datetime.now() + timedelta(days=days_valid)).strftime("%Y-%m-%d"),
            product_type
        ))
        
        conn.commit()
        conn.close()
        
        logger.info(f"✅ تم إنشاء ترخيص جديد: {license_key} للعميل: {customer_name}")
        
        return jsonify({
            'success': True,
            'licenseKey': license_key,
            'message': f'تم إنشاء الترخيص للعميل: {customer_name}'
        })
        
    except Exception as e:
        logger.error(f"❌ خطأ في إنشاء الترخيص: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

# ⚠️ **هذا الجزء مهم جداً للتشغيل على Render**
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)