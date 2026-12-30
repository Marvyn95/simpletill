from __init__ import app, db
from flask import Flask, render_template, request, redirect, url_for, flash, session
from bson import ObjectId
from werkzeug.security import generate_password_hash, check_password_hash
import json
import datetime
from decimal import Decimal


@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        organization = request.form.get('organization')

        if db.organizations.find_one({'name': organization}) is not None:
            flash('Organization already exists!', 'error')
            return redirect(url_for('signup'))

        if db.users.find_one({'username': request.form.get('username')}) is not None:
            flash('Username already exists!', 'error')
            return redirect(url_for('signup'))

        with open('../config.json') as config_file:
            config = json.load(config_file)

        if request.form.get('admin_password') != config.get('admin_password'):
            flash('Invalid admin password!', 'error')
            return redirect(url_for('signup'))

        inserted_organization = db.organizations.insert_one({'name': organization})
        
        organization_id = inserted_organization.inserted_id
        username = request.form.get('username')
        password = request.form.get('password')
        hashed_password = generate_password_hash(password)
        
        db.users.insert_one({
            'username': username,
            'password': hashed_password,
            'organization_id': str(organization_id),
            'role': 'manager'
            })
        
        flash('Account created successfully!', 'success')
        return redirect(url_for('login'))
    return render_template('signup.html')


@app.route('/')
@app.route('/signin', methods=['GET', 'POST'])
def signin():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        user = db.users.find_one({'username': username})

        if not user:
            flash('Invalid username!', 'error')
            return redirect(url_for('signin'))

        if not check_password_hash(user.get('password'), password):
            flash('Invalid password!', 'error')
            return redirect(url_for('signin'))

        if user.get('inactive'):
            flash('Account is inactive!', 'error')
            return redirect(url_for('signin'))

        session['user_id'] = str(user.get('_id'))
        session['login_time'] = datetime.datetime.now().strftime('%H:%M ')

        flash('Signed in successfully!', 'success')
        return redirect(url_for('home'))
    return render_template('signin.html')


@app.route('/home')
@app.route('/transactions')
def home():
    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})
    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})
    
    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    branches = list(db.branches.find({'organization_id': user.get('organization_id')}))

    user['branch'] = db.branches.find_one({'_id': ObjectId(user.get('branch_id'))})

    stock_items_query = {'organization_id': user.get('organization_id')}
    transaction_query = {'organization_id': user.get('organization_id')}

    if session.get('selected_branch_id'):
        transaction_query['branch_id'] = session.get('selected_branch_id')
        stock_items_query['branch_id'] = session.get('selected_branch_id')

    if user.get('branch_id'):
        transaction_query['branch_id'] = user.get('branch_id')
        stock_items_query['branch_id'] = user.get('branch_id')

    transactions = list(db.transactions.find(transaction_query).sort('timestamp', -1))
    stock_items = list(db.inventory.find(stock_items_query))

    for item in stock_items:
        item['_id'] = str(item['_id'])

    for tx in transactions:
        tx['_id'] = str(tx['_id'])
        tx['branch'] = next((b for b in branches if str(b['_id']) == str(tx.get('branch_id'))), None)

        if tx.get('transaction_type') == 'sale':
            for item in tx.get('items', []):
                item_name = next((s.get('name') for s in stock_items if str(s['_id']) == str(item.get('item_id'))), None)
                item['item_name'] = item_name if item_name else ''
        
        tx['timestamp_edited'] = tx.get('timestamp').strftime('%d %b %Y') if tx.get('timestamp') else ''

    today = datetime.datetime.today()
    return render_template('transactions.html',
                           user=user,
                           organization=organization,
                           stock_items=stock_items,
                           branches=branches,
                           transactions=transactions,
                           today=today
                           )

@app.route('/signout')
def signout():
    session.clear()
    flash('Signed out successfully!', 'success')
    return redirect(url_for('signin'))


@app.route('/inventory')
def inventory():
    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})
    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})
    
    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    user['branch'] = db.branches.find_one({'_id': ObjectId(user.get('branch_id'))})
    branches = list(db.branches.find({'organization_id': user.get('organization_id')}))

    items_query = {'organization_id': user.get('organization_id')}

    if session.get('selected_branch_id'):
        items_query['branch_id'] = session.get('selected_branch_id')
    
    if user.get('branch_id'):
        items_query['branch_id'] = user.get('branch_id')

    items = list(db.inventory.find(items_query).sort('name', 1))

    today = datetime.datetime.today()

    return render_template('inventory.html',
                           user=user,
                           organization=organization,
                           items=items,
                           branches=branches,
                           today=today
                           )


@app.route('/reports')
def reports():
    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})
    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})
    
    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    user['branch'] = db.branches.find_one({'_id': ObjectId(user.get('branch_id'))})

    selected_date = datetime.datetime.strptime(request.args.get('date'), '%Y-%m-%d')

    today = datetime.datetime.today()
    return render_template('reports.html', user=user, organization=organization, today=today)


@app.route('/organization')
def organization():
    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})
    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})
    
    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    if user.get('role') not in ['admin', 'manager']:
        flash('You do not have permission to view organization details!', 'error')
        return redirect(url_for('home'))

    user['branch'] = db.branches.find_one({'_id': ObjectId(user.get('branch_id'))})

    branches = list(db.branches.find({'organization_id': user.get('organization_id')}))

    employees = list(db.users.find({'organization_id': user.get('organization_id')}))

    branches = list(db.branches.find({'organization_id': user.get('organization_id')}))

    for employee in employees:
        employee['branch'] = next((branch.get('name') for branch in branches if str(branch.get('_id')) == str(employee.get('branch_id'))), None)
    today = datetime.datetime.today()
    return render_template('organization.html',
                           user=user,
                           organization=organization,
                           branches=branches,
                           employees=employees,
                           today=today
                           )


@app.route('/organization/update', methods=['POST'])
def organization_update():
    
    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})
    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})
    
    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    if user.get('role') not in ['admin', 'manager']:
        flash('You do not have permission to update organization details!', 'error')
        return redirect(url_for('organization'))

    db.organizations.update_one(
        {'_id': organization['_id']},
        {'$set': {
            'name': request.form.get('name'),
            'tin': request.form.get('tin')
        }}
    )

    flash('Organization details updated successfully!', 'success')
    return redirect(url_for('organization'))


@app.route('/organization/branches/add', methods=['POST'])
def organization_branches_add():
    
    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})
    
    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})
    
    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    if user.get('role') not in ['admin', 'manager']:
        flash('You do not have permission to add branches!', 'error')
        return redirect(url_for('organization'))

    name = request.form.get('name')
    location = request.form.get('location')
    role = request.form.get('role')

    db.branches.insert_one({
        'name': name,
        'location': location,
        'role': role,
        'organization_id': str(organization.get('_id'))
    })

    flash('Branch added successfully!', 'success')
    return redirect(url_for('organization'))


@app.route('/organization/employees/add', methods=['POST'])
def organization_employees_add():
    
    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})
    
    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})
    
    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    if user.get('role') not in ['admin', 'manager']:
        flash('You do not have permission to add employees!', 'error')
        return redirect(url_for('organization'))

    name = request.form.get('name')
    password = request.form.get('password')
    branch_id = request.form.get('branch_id')
    role = request.form.get('role')

    user = db.users.find_one({'username': name, 'organization_id': str(organization.get('_id'))})

    if user:
        flash('User already exists!', 'error')
        return redirect(url_for('organization'))

    if request.form.get('role') in ['cashier'] and not request.form.get('branch_id'):
        flash('Cashier must be assigned to a branch!', 'error')
        return redirect(url_for('organization'))

    db.users.insert_one({
        'username': name,
        'role': role,
        'password': generate_password_hash(password),
        'branch_id': str(branch_id) if branch_id else None,
        'organization_id': str(organization.get('_id'))
    })

    flash('Employee added successfully!', 'success')
    return redirect(url_for('organization'))


@app.route('/organization/branches/edit', methods=['POST'])
def organization_branches_edit():
    
    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})
    
    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})
    
    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    branch_id = request.form.get('branch_id')
    name = request.form.get('name')
    location = request.form.get('location')

    db.branches.update_one(
        {'_id': ObjectId(branch_id)},
        {'$set': {
            'name': name,
            'location': location
        }}
    )

    flash('Branch updated successfully!', 'success')
    return redirect(url_for('organization'))


@app.route('/organization/branches/delete', methods=['POST'])
def organization_branches_delete():
    
    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})
    
    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})
    
    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    branch_id = request.form.get('branch_id')
    db.branches.delete_one({'_id': ObjectId(branch_id)})

    flash('Branch deleted successfully!', 'success')
    return redirect(url_for('organization'))


@app.route('/organization/employees/edit', methods=['POST'])
def organization_employees_edit():
    
    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})
    
    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})
    
    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    employee_id = request.form.get('employee_id')
    name = request.form.get('name')
    branch_id = str(request.form.get('branch_id'))
    role = request.form.get('role')

    user = db.users.find_one({'username': name, 'organization_id': organization.get('_id'), '_id': {'$ne': ObjectId(employee_id)}})
    
    if user:
        flash('Username already exists!', 'error')
        return redirect(url_for('organization'))

    db.users.update_one(
        {'_id': ObjectId(employee_id)},
        {'$set': {
            'username': name,
            'role': role,
            'branch_id': str(branch_id) if branch_id else None,
        }}
    )

    flash('Employee updated successfully!', 'success')
    return redirect(url_for('organization'))

@app.route('/organization/employees/delete', methods=['POST'])
def organization_employees_delete():
    
    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})
    
    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})
    
    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    if user.get('role') not in ['admin', 'manager']:
        flash('You do not have permission to delete employees!', 'error')
        return redirect(url_for('organization'))

    employee_id = request.form.get('employee_id')

    if employee_id == str(user.get('_id')):
        flash('You cannot delete yourself!', 'error')
        return redirect(url_for('organization'))

    transaction = db.transactions.find_one({'employee_id': ObjectId(employee_id)})

    if transaction:
        flash('Cannot delete employee with existing transactions!, block employee access instead', 'error')
        return redirect(url_for('organization'))

    db.users.delete_one({'_id': ObjectId(employee_id)})

    flash('Employee deleted successfully!', 'success')
    return redirect(url_for('organization'))


@app.route('/organization/employees/block', methods=['POST'])
def organization_employees_block():
    
    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})
    
    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})
    
    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    if user.get('role') not in ['admin', 'manager']:
        flash('You do not have permission to update employee passwords!', 'error')
        return redirect(url_for('organization'))

    employee_id = request.form.get('employee_id')

    if employee_id == str(user.get('_id')):
        flash('You cannot block yourself!', 'error')
        return redirect(url_for('organization'))

    employee = db.users.find_one({'_id': ObjectId(employee_id), 'organization_id': str(organization.get('_id'))})

    if not employee:
        flash('Employee not found!', 'error')
        return redirect(url_for('organization'))

    db.users.update_one(
        {'_id': ObjectId(employee_id)},
        {'$set': {'inactive': not employee.get('inactive', False)}}
    )

    flash('Employee access updated successfully!', 'success')
    return redirect(url_for('organization'))


@app.route('/organization/employees/update_password', methods=['POST'])
def organization_employees_update_password():
    
    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})
    
    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})
    
    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    if user.get('role') not in ['admin', 'manager']:
        flash('You do not have permission to update employee passwords!', 'error')
        return redirect(url_for('organization'))

    employee_id = request.form.get('employee_id')
    new_password = request.form.get('new_password')

    employee = db.users.find_one({'_id': ObjectId(employee_id), 'organization_id': str(organization.get('_id'))})

    if not employee:
        flash('Employee not found!', 'error')
        return redirect(url_for('organization'))

    db.users.update_one(
        {'_id': ObjectId(employee_id)},
        {'$set': {'password': generate_password_hash(new_password)}}
    )

    flash('Employee password updated successfully!', 'success')
    return redirect(url_for('organization'))


@app.route('/organization/inventory/add_inventory_item', methods=['POST'])
def add_inventory_item():
    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})

    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})

    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    if user.get('role') not in ['admin', 'manager']:
        flash('You do not have permission to add inventory items!', 'error')
        return redirect(url_for('inventory'))

    
    branch_id = str(request.form.get('branch_id'))
    name = request.form.get('name')
    units = request.form.get('units')

    item = db.inventory.find_one({'name': name, 'branch_id': branch_id, 'organization_id': str(organization.get('_id'))})
    if item:
        flash('Inventory item with this name already exists!', 'error')
        return redirect(url_for('inventory'))

    db.inventory.insert_one({
        'branch_id': branch_id,
        'name': name,
        'units': units,
        'organization_id': str(organization.get('_id')),
    })

    flash('Inventory item added successfully!', 'success')
    return redirect(url_for('inventory'))


@app.route('/organization/inventory/update_inventory_item', methods=['POST'])
def update_inventory_item():

    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})

    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})

    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    if user.get('role') not in ['admin', 'manager']:
        flash('You do not have permission to update inventory items!', 'error')
        return redirect(url_for('inventory'))

    item_id = str(request.form.get('id'))
    branch_id = str(request.form.get('branch_id'))
    name = request.form.get('name')
    units = request.form.get('units')
    quantity = request.form.get('quantity')
    price = request.form.get('price')

    item = db.inventory.find_one({'name': name, 'branch_id': branch_id, 'organization_id': str(organization.get('_id')), '_id': {'$ne': ObjectId(item_id)}})
    
    if item:
        flash('Inventory item with this name already exists!', 'error')
        return redirect(url_for('inventory'))

    db.inventory.update_one(
        {'_id': ObjectId(item_id), 'organization_id': str(organization.get('_id'))},
        {'$set': {
            'branch_id': branch_id,
            'name': name,
            'units': units,
            'quantity': float(quantity) if quantity else 0,
            'price': float(price) if price else 0
        }}
    )

    flash('Inventory item updated successfully!', 'success')
    return redirect(url_for('inventory'))


@app.route('/organization/inventory/restock_inventory_item', methods=['POST'])
def restock_inventory_item():

    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})

    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})

    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    if user.get('role') not in ['admin', 'manager']:
        flash('You do not have permission to restock inventory items!', 'error')
        return redirect(url_for('inventory'))

    item_id = request.form.get('item_id')
    quantity = request.form.get('quantity')
    unit_cost = request.form.get('unit_cost')

    item = db.inventory.find_one({'_id': ObjectId(item_id), 'organization_id': str(organization.get('_id'))})

    if not item:
        flash('Inventory item not found!', 'error')
        return redirect(url_for('inventory'))

    db.inventory_movement.insert_one({
        'quantity': float(quantity) if quantity else 0,
        'unit_cost': float(unit_cost) if unit_cost else 0,
        'movement_type': 'restock',
        'date': datetime.datetime.now(),
        'user_id': str(user.get('_id')),
        'item_id': str(item.get('_id')),
        'organization_id': str(organization.get('_id')),
    })

    new_quantity = float(item.get('quantity', 0)) + (float(quantity) if quantity else 0)

    db.inventory.update_one(
        {'_id': ObjectId(item_id), 'organization_id': str(organization.get('_id'))},
        {'$set': {'quantity': new_quantity}}
    )

    flash('Inventory item restocked successfully!', 'success')
    return redirect(url_for('inventory'))


@app.route('/organization/inventory/delete_inventory_item', methods=['POST'])
def delete_inventory_item():

    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})

    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})

    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    if user.get('role') not in ['admin', 'manager']:
        flash('You do not have permission to delete inventory items!', 'error')
        return redirect(url_for('inventory'))

    item_id = request.form.get('item_id')

    item = db.inventory.find_one({'_id': ObjectId(item_id), 'organization_id': str(organization.get('_id'))})

    if not item:
        flash('Inventory item not found!', 'error')
        return redirect(url_for('inventory'))

    if float(item.get('quantity', 0)) > 0:
        flash('Cannot delete inventory item with existing stock!', 'error')
        return redirect(url_for('inventory'))

    item_history = list(db.inventory_movement.find({'item_id': str(item.get('_id')), 'organization_id': str(organization.get('_id'))}))
    if len(item_history) > 0:
        flash('Cannot delete inventory item with movement history!', 'error')
        return redirect(url_for('inventory'))

    db.inventory.delete_one({'_id': ObjectId(item_id), 'organization_id': str(organization.get('_id'))})

    flash('Inventory item deleted successfully!', 'success')
    return redirect(url_for('inventory'))


@app.route('/organization/inventory/stock_movement', methods=['GET'])
def stock_movement():
    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})

    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})

    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    if user.get('role') not in ['admin', 'manager']:
        flash('You do not have permission to view stock movements!', 'error')
        return redirect(url_for('inventory'))

    user['branch'] = db.branches.find_one({'_id': ObjectId(user.get('branch_id'))}) if user.get('branch_id') else None

    branches = list(db.branches.find({'organization_id': str(organization.get('_id'))}))

    stock_movements_query = {'organization_id': str(organization.get('_id'))}
    items_query = {'organization_id': str(organization.get('_id'))}

    if session.get('selected_branch_id'):
        items_query['branch_id'] = session.get('selected_branch_id')

    if user.get('branch_id'):
        items_query['branch_id'] = str(user.get('branch_id'))

    items = list(db.inventory.find(items_query).sort('name', 1))

    items_ids = [str(item.get('_id')) for item in items]

    if items_ids:
        stock_movements_query['item_id'] = {'$in': items_ids}

    stock_movements = list(db.inventory_movement.find(stock_movements_query).sort('date', -1))
    
    employees = list(db.users.find({'organization_id': str(organization.get('_id'))}))

    for movement in stock_movements:
        item = next((i for i in items if str(i.get('_id')) == movement.get('item_id')), None)
        employee = next((e for e in employees if str(e.get('_id')) == movement.get('user_id')), None)
        movement['user_name'] = employee.get('username') if employee else 'Unknown'
        movement['item_name'] = item.get('name') if item else 'Unknown'
        movement['formatted_date'] = movement.get('date').strftime('%d %b %Y') if movement.get('date') else 'Unknown'

    return render_template('stock_movement.html', movements=stock_movements, user=user, organization=organization, branches=branches)


@app.route('/organization/inventory/stock_movement/edit', methods=['POST'])
def edit_stock_movement():
    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})

    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})

    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    if user.get('role') not in ['admin', 'manager']:
        flash('You do not have permission to edit stock movements!', 'error')
        return redirect(url_for('stock_movement'))

    movement_id = request.form.get('movement_id')
    quantity = request.form.get('quantity')
    unit_cost = request.form.get('unit_cost')

    movement = db.inventory_movement.find_one({'_id': ObjectId(movement_id), 'organization_id': str(organization.get('_id'))})

    if not movement:
        flash('Stock movement not found!', 'error')
        return redirect(url_for('stock_movement'))

    db.inventory.update_one(
        {'_id': ObjectId(movement.get('item_id')), 'organization_id': str(organization.get('_id'))},
        {'$inc': {'quantity': float(quantity) - movement.get('quantity', 0)}}
    )

    db.inventory_movement.update_one(
        {'_id': ObjectId(movement_id), 'organization_id': str(organization.get('_id'))},
        {'$set': {'quantity': float(quantity), 'unit_cost': float(unit_cost)}}
    )

    flash('Stock movement updated successfully!', 'success')
    return redirect(url_for('stock_movement'))

@app.route('/organization/inventory/stock_movement/delete', methods=['POST'])
def delete_stock_movement():
    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})

    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})

    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    if user.get('role') not in ['admin', 'manager']:
        flash('You do not have permission to delete stock movements!', 'error')
        return redirect(url_for('stock_movement'))

    movement_id = request.form.get('movement_id')

    movement = db.inventory_movement.find_one({'_id': ObjectId(movement_id), 'organization_id': str(organization.get('_id'))})

    if not movement:
        flash('Stock movement not found!', 'error')
        return redirect(url_for('stock_movement'))

    db.inventory.update_one(
        {'_id': ObjectId(movement.get('item_id')), 'organization_id': str(organization.get('_id'))},
        {'$inc': {'quantity': -movement.get('quantity', 0)}}
    )

    db.inventory_movement.delete_one({'_id': ObjectId(movement_id), 'organization_id': str(organization.get('_id'))})

    flash('Stock movement deleted successfully!', 'success')
    return redirect(url_for('stock_movement'))


@app.route('/transactions/new_sale', methods=['POST'])
def new_sale():
    if request.method != 'POST':
        return redirect(url_for('transactions'))

    if 'user_id' not in session:
        return redirect(url_for('signin'))
    
    user = db.users.find_one({'_id': ObjectId(session['user_id'])})

    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})

    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    tx_type = request.form.get('transaction_type')
    branch_id = request.form.get('branch_id')

    raw_items = request.form.get('items', '[]')
    
    try:
        items = json.loads(raw_items)
    except ValueError:
        items = []

    if not items:
        flash('No items provided for the sale!', 'error')
        return redirect(url_for('transactions'))

    total_paid = Decimal(request.form.get('total_paid', '0'))

    customer_name = request.form.get('customer_name', '').strip()
    customer_phone = request.form.get('customer_phone', '').strip()

    computed_total = Decimal('0')
    for item in items:
        unit_price = Decimal(item.get('unit_price', '0'))
        quantity = Decimal(item.get('quantity', '0'))
        computed_total += unit_price * quantity

    transaction_details = {
        'organization_id': str(organization.get('_id')),
        'user_id': str(user.get('_id')),
        'transaction_type': tx_type,
        'branch_id': branch_id,
        'items': items,
        'total_paid': str(total_paid),
        'computed_total': str(computed_total),
        'customer_name': customer_name,
        'customer_phone': customer_phone,
        'timestamp': datetime.datetime.now()
    }

    db.transactions.insert_one(transaction_details)

    for item in items:
        print(f"Processing item: {item}")
        db.inventory.update_one(
            {'_id': ObjectId(item.get('item_id'))},
            {'$inc': {'quantity': -float(item.get('quantity', '0'))}}
        )

    flash('Sale recorded successfully!', 'success')
    return redirect(url_for('home'))


@app.route('/transactions/view/<id>', methods=['GET'])
def view_transaction(id):
    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})

    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})

    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    transaction = db.transactions.find_one({'_id': ObjectId(id), 'organization_id': str(organization.get('_id'))})

    if not transaction:
        flash('Transaction not found!', 'error')
        return redirect(url_for('home'))

    branches = list(db.branches.find({'organization_id': str(organization.get('_id'))}))
        
    user['branch'] = next((branch for branch in branches if str(branch.get('_id')) == user.get('branch_id')), None)

    transaction['branch_name'] = next((branch.get('name') for branch in branches if str(branch.get('_id')) == transaction.get('branch_id')), None)
    transaction['employee'] = db.users.find_one({'_id': ObjectId(transaction.get('user_id'))})

    inventory_items = list(db.inventory.find({'organization_id': str(organization.get('_id')), 'branch_id': transaction.get('branch_id')}))
    
    for i in inventory_items:
        i['_id'] = str(i.get('_id'))

    for tx_item in transaction.get('items', []):
        inventory_item = next((i for i in inventory_items if str(i.get('_id')) == str(tx_item.get('item_id'))), None)
        tx_item['item_name'] = inventory_item.get('name') if inventory_item else None

    today = datetime.datetime.today()
    return render_template('view_transaction.html',
                           user=user,
                           organization=organization,
                           transaction=transaction,
                           branches=branches,
                           stock_items=inventory_items,
                           today=today
                           )

@app.route('/transactions/sale/edit', methods=['POST'])
def edit_sale_transaction():
    if 'user_id' not in session:
        return redirect(url_for('signin'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})

    if not user:
        session.clear()
        return redirect(url_for('signin'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})

    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('signin'))

    transaction_id = request.form.get('transaction_id')
    transaction_type = request.form.get('transaction_type')
    branch_id = request.form.get('branch_id')
    
    raw_items = request.form.get('items', '[]')
    items = json.loads(raw_items)

    total_paid = float(request.form.get('total_paid', 0))

    customer_name = request.form.get('customer_name')
    customer_phone = request.form.get('customer_phone')
    edit_notes = request.form.get('notes')

    computed_total = 0
    for item in items:
        unit_price = float(item.get('unit_price', 0))
        quantity = int(item.get('quantity', 0))
        computed_total += unit_price * quantity

    transaction = db.transactions.find_one({'_id': ObjectId(transaction_id)})

    if not transaction:
        flash('Transaction not found!', 'error')
        return redirect(url_for('view_transactions'))

    for item in transaction.get('items', []):
        db.inventory.update_one(
            {'_id': ObjectId(item.get('item_id'))},
            {'$inc': {'quantity': item.get('quantity', 0)}}
        )

    for item in items:
        db.inventory.update_one(
            {'_id': ObjectId(item.get('item_id'))},
            {'$inc': {'quantity': -item.get('quantity', 0)}}
        )

    db.transactions.update_one(
        {'_id': ObjectId(transaction_id)},
        {'$set': {
            'transaction_type': transaction_type,
            'branch_id': branch_id,
            'items': items,
            'total_paid': str(total_paid),
            'computed_total': str(computed_total),
            'customer_name': customer_name,
            'customer_phone': customer_phone,
            'edit_notes': edit_notes,
        }}
    )

    flash('Transaction updated successfully!', 'success')
    return redirect(url_for('view_transaction', id=transaction_id))

@app.route('/transactions/sale/delete', methods=['POST'])
def delete_sale_transaction():

    if 'user_id' not in session:
        flash('You must be logged in to delete a transaction.', 'error')
        return redirect(url_for('login'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})

    if not user:
        flash('User not found!', 'error')
        return redirect(url_for('login'))

    if user.get('role') not in ['admin', 'manager']:
        flash('You do not have permission to delete this transaction.', 'error')
        return redirect(url_for('view_transactions'))

    transaction_id = request.form.get('transaction_id')
    transaction = db.transactions.find_one({'_id': ObjectId(transaction_id)})

    if not transaction:
        flash('Transaction not found!', 'error')
        return redirect(url_for('view_transactions'))

    for item in transaction.get('items', []):
        db.inventory.update_one(
            {'_id': ObjectId(item.get('item_id'))},
            {'$inc': {'quantity': item.get('quantity', 0)}}
        )

    db.transactions.delete_one({'_id': ObjectId(transaction_id)})

    flash('Transaction deleted successfully!', 'success')
    return redirect(url_for('home'))


@app.route('/expenses/new', methods=['POST'])
def new_expense():
    if 'user_id' not in session:
        flash('You must be logged in to add an expense.', 'error')
        return redirect(url_for('login'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})

    if not user:
        flash('User not found!', 'error')
        return redirect(url_for('login'))

    branch_id = request.form.get('branch_id')
    items = request.form.get('items')
    total_paid = request.form.get('total_paid')

    db.transactions.insert_one({
        'organization_id': str(user.get('organization_id')),
        'branch_id': str(branch_id),
        'user_id': str(user.get('_id')),
        'transaction_type': 'expense',
        'items': items,
        'total_paid': total_paid,
        'timestamp': datetime.datetime.now()
    })

    flash('Expense added successfully!', 'success')
    return redirect(url_for('home'))


@app.route('/expenses/<id>', methods=['GET'])
def view_expense(id):
    if 'user_id' not in session:
        flash('You must be logged in to view an expense.', 'error')
        return redirect(url_for('login'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})

    if not user:
        flash('User not found!', 'error')
        return redirect(url_for('login'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})

    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('view_transactions'))

    branches = list(db.branches.find({'organization_id': str(user.get('organization_id'))}))

    user['branch'] = db.branches.find_one({'_id': ObjectId(user.get('branch_id'))})

    expense = db.transactions.find_one({'_id': ObjectId(id), 'transaction_type': 'expense'})

    if not expense:
        flash('Expense not found!', 'error')
        return redirect(url_for('home'))

    expense['branch'] = db.branches.find_one({'_id': ObjectId(expense.get('branch_id'))})
    expense['user'] = db.users.find_one({'_id': ObjectId(expense.get('user_id'))})
    today = datetime.datetime.today()
    return render_template('view_expense.html',
                           expense=expense,
                           user=user,
                           organization=organization,
                           branches=branches,
                           today=today
                           )


@app.route('/expenses/delete', methods=['POST'])
def delete_expense():

    if 'user_id' not in session:
        flash('You must be logged in to delete an expense.', 'error')
        return redirect(url_for('login'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})

    if not user:
        flash('User not found!', 'error')
        return redirect(url_for('login'))

    transaction_id = request.form.get('transaction_id')

    expense = db.transactions.find_one({'_id': ObjectId(transaction_id)})

    if not expense:
        flash('Expense not found!', 'error')
        return redirect(url_for('view_expense', id=transaction_id))
    
    db.transactions.delete_one({'_id': ObjectId(transaction_id)})

    flash('Expense deleted successfully!', 'success')
    return redirect(url_for('home'))


@app.route('/expenses/edit', methods=['POST'])
def edit_expense():
    if 'user_id' not in session:
        flash('You must be logged in to edit an expense.', 'error')
        return redirect(url_for('login'))

    user = db.users.find_one({'_id': ObjectId(session['user_id'])})

    if not user:
        flash('User not found!', 'error')
        session.clear()
        return redirect(url_for('login'))

    organization = db.organizations.find_one({'_id': ObjectId(user.get('organization_id'))})

    if not organization:
        flash('Organization not found!', 'error')
        return redirect(url_for('view_transactions'))

    transaction_id = ObjectId(request.form.get('transaction_id'))

    expense = db.transactions.find_one({'_id': transaction_id})

    if not expense:
        flash('Expense not found!', 'error')
        return redirect(url_for('view_expense', id=transaction_id))

    transaction_id = ObjectId(request.form.get('transaction_id'))
    branch_id = request.form.get('branch_id')
    items = request.form.get('items')
    total_paid = request.form.get('total_paid')

    db.transactions.update_one(
        {'_id': transaction_id},
        {'$set': {
            'branch_id': str(branch_id),
            'items': str(items),
            'total_paid': float(total_paid)
        }}
    )

    flash('Expense updated successfully!', 'success')
    return redirect(url_for('view_expense', id=transaction_id))


@app.route('/select_branch', methods=['POST'])
def select_branch():
    branch_id = request.form.get('branch_id')
    if branch_id:
        session['selected_branch_id'] = branch_id
    else:
        session.pop('selected_branch_id', None)
    return redirect(request.referrer or url_for('home'))


@app.route('/generate_current_balance_report', methods=['POST'])
def generate_current_balance_report():

    date = request.form.get('date')

    if not date:
        flash('Please select a valid date.', 'error')
        return redirect(request.referrer or url_for('home'))
    
    return redirect(url_for('reports', date=date))
    


