import json
from django.http import JsonResponse, HttpResponse
from django.shortcuts import render, redirect
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User, Group
from django.db.models import Sum, Count
from django.utils import timezone
from datetime import datetime, timedelta
import csv
from .models import Product, Sale, Category


def ensure_roles():
    """Ensure required groups exist."""
    Group.objects.get_or_create(name='Admin')
    Group.objects.get_or_create(name='Accountant')


def is_admin(user):
    return user.is_authenticated and (user.is_superuser or user.groups.filter(name='Admin').exists())


@login_required(login_url='login')
def index(request):
    """Renders the main POS page with all products."""
    products = Product.objects.all()
    categories = Category.objects.all()
    # Optional profile image URL if your User has a related profile with an image field
    profile_image_url = None
    try:
        profile = getattr(request.user, 'profile', None)
        if profile is not None:
            image = getattr(profile, 'image', None)
            if image:
                # image may be a File/ImageField; prefer .url when available
                profile_image_url = getattr(image, 'url', None) or (str(image) if image else None)
    except Exception:
        profile_image_url = None

    context = {
        'products': products,
        'categories': categories,
        'profile_image_url': profile_image_url,
    }
    return render(request, 'pos_app/pos_template.html', context)


@login_required(login_url='login')
@csrf_exempt
def api_add_to_cart(request):
    """API endpoint to add a product to the cart. Requires login."""
    if request.method == 'POST':
        data = json.loads(request.body)
        sku = data.get('sku')
        quantity = int(data.get('quantity', 1))

        try:
            product = Product.objects.get(sku=sku)
            if product.stock < quantity:
                return JsonResponse({'success': False, 'message': 'Not enough stock'}, status=400)
            return JsonResponse({'success': True, 'product': {
                'sku': product.sku,
                'name': product.name,
                'price': float(product.price),
                'quantity': quantity
            }})
        except Product.DoesNotExist:
            return JsonResponse({'success': False, 'message': 'Product not found'}, status=404)
    return JsonResponse({'success': False, 'message': 'Invalid request method'}, status=405)


@login_required(login_url='login')
@csrf_exempt
def api_checkout(request):
    """API endpoint to process the checkout. Requires login."""
    if request.method == 'POST':
        data = json.loads(request.body)
        cart = data.get('cart')
        payment_method = data.get('payment_method')

        # --- Tax & Discount Calculation ---
        subtotal = sum(item['price'] * item['quantity'] for item in cart)
        discount_rate = 0.05
        discount_amount = subtotal * discount_rate
        subtotal_after_discount = subtotal - discount_amount
        tax_rate = 0.10
        tax_amount = subtotal_after_discount * tax_rate
        total = subtotal_after_discount + tax_amount

        # Update inventory and create sale record
        for item in cart:
            try:
                product = Product.objects.get(sku=item['sku'])
                product.stock -= item['quantity']
                product.save()
            except Product.DoesNotExist:
                pass

        sale = Sale.objects.create(
            items_json=json.dumps(cart),
            subtotal=subtotal,
            tax=tax_amount,
            total=total,
            discount=discount_amount,
            payment_method=payment_method,
            cashier=request.user.username if request.user.is_authenticated else 'admin'
        )

        return JsonResponse({'success': True, 'sale_id': str(sale.sale_id), 'total': float(total)})
    return JsonResponse({'success': False, 'message': 'Invalid request method'}, status=405)


# ---------------- Settings (Admin only) ----------------
@login_required(login_url='login')
@user_passes_test(is_admin, login_url='login')
def settings_page(request):
    """List users and simple management UI (Admin only)."""
    ensure_roles()

    users = User.objects.all().order_by('username')
    user_roles = []
    for u in users:
        if u.is_superuser or u.groups.filter(name='Admin').exists():
            role = 'Admin'
        elif u.groups.filter(name='Accountant').exists():
            role = 'Accountant'
        else:
            role = 'Unassigned'
        user_roles.append((u, role))

    return render(request, 'settings/index.html', {
        'user_roles': user_roles,
    })


@login_required(login_url='login')
@user_passes_test(is_admin, login_url='login')
def create_user(request):
    """Create a user and assign a role (Admin/Accountant)."""
    ensure_roles()
    if request.method != 'POST':
        return redirect('settings')

    username = (request.POST.get('username') or '').strip()
    password = (request.POST.get('password') or '').strip()
    role = (request.POST.get('role') or 'Accountant').strip()

    error = None
    if not username or not password:
        error = 'Username and password are required.'
    elif User.objects.filter(username=username).exists():
        error = 'Username already exists.'

    if error:
        users = User.objects.all().order_by('username')
        user_roles = []
        for u in users:
            if u.is_superuser or u.groups.filter(name='Admin').exists():
                r = 'Admin'
            elif u.groups.filter(name='Accountant').exists():
                r = 'Accountant'
            else:
                r = 'Unassigned'
            user_roles.append((u, r))
        return render(request, 'settings/index.html', {'user_roles': user_roles, 'error': error})

    user = User.objects.create_user(username=username, password=password)
    if role == 'Admin':
        user.groups.add(Group.objects.get(name='Admin'))
        user.is_staff = True
    else:
        user.groups.add(Group.objects.get(name='Accountant'))
        user.is_staff = False
    user.save()
    return redirect('settings')


@login_required(login_url='login')
@user_passes_test(is_admin, login_url='login')
def delete_user(request, user_id: int):
    """Delete a user (not yourself or superusers)."""
    if request.method != 'POST':
        return redirect('settings')
    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return redirect('settings')

    # Prevent deleting yourself or superusers
    if user == request.user or user.is_superuser:
        return redirect('settings')

    user.delete()
    return redirect('settings')


# ---------------- History (Transaction History) ----------------
@login_required(login_url='login')
def history_page(request):
    """Show daily transaction summaries grouped by date."""
    # Get date range from request parameters
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    
    # Default to last 30 days if no date range specified
    if not start_date or not end_date:
        end_date = timezone.now().date()
        start_date = end_date - timedelta(days=30)
    else:
        start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
    
    # Get daily summaries
    daily_sales = Sale.objects.filter(
        timestamp__date__range=[start_date, end_date]
    ).extra(
        select={'date': 'date(timestamp)'}
    ).values('date').annotate(
        total_sales=Sum('total'),
        transaction_count=Count('id'),
        total_tax=Sum('tax'),
        total_discount=Sum('discount')
    ).order_by('-date')
    
    context = {
        'daily_sales': daily_sales,
        'start_date': start_date,
        'end_date': end_date,
    }
    return render(request, 'pos_app/history.html', context)


@login_required(login_url='login')
def history_detail(request, date):
    """Get detailed transactions for a specific date."""
    try:
        target_date = datetime.strptime(date, '%Y-%m-%d').date()
    except ValueError:
        return JsonResponse({'error': 'Invalid date format'}, status=400)
    
    sales = Sale.objects.filter(timestamp__date=target_date).order_by('-timestamp')
    
    transactions = []
    for sale in sales:
        items = json.loads(sale.items_json)
        transactions.append({
            'sale_id': str(sale.sale_id),
            'timestamp': sale.timestamp.strftime('%H:%M:%S'),
            'cashier': sale.cashier,
            'payment_method': sale.payment_method,
            'subtotal': float(sale.subtotal),
            'tax': float(sale.tax),
            'discount': float(sale.discount),
            'total': float(sale.total),
            'items': items
        })
    
    return JsonResponse({'transactions': transactions})


@login_required(login_url='login')
def export_history(request):
    """Export transaction history as CSV."""
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    
    if not start_date or not end_date:
        return JsonResponse({'error': 'Date range required'}, status=400)
    
    try:
        start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
    except ValueError:
        return JsonResponse({'error': 'Invalid date format'}, status=400)
    
    sales = Sale.objects.filter(
        timestamp__date__range=[start_date, end_date]
    ).order_by('-timestamp')
    
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="sales_history_{start_date}_to_{end_date}.csv"'
    
    writer = csv.writer(response)
    writer.writerow([
        'Sale ID', 'Date', 'Time', 'Cashier', 'Payment Method', 
        'Items', 'Subtotal', 'Tax', 'Discount', 'Total'
    ])
    
    for sale in sales:
        items = json.loads(sale.items_json)
        items_str = '; '.join([f"{item['name']} x{item['quantity']}" for item in items])
        
        writer.writerow([
            str(sale.sale_id),
            sale.timestamp.strftime('%Y-%m-%d'),
            sale.timestamp.strftime('%H:%M:%S'),
            sale.cashier,
            sale.payment_method,
            items_str,
            float(sale.subtotal),
            float(sale.tax),
            float(sale.discount),
            float(sale.total)
        ])
    
    return response


@login_required(login_url='login')
def print_receipt(request, sale_id):
    """Generate a printable receipt for a specific sale."""
    try:
        sale = Sale.objects.get(sale_id=sale_id)
    except Sale.DoesNotExist:
        return JsonResponse({'error': 'Sale not found'}, status=404)
    
    items = json.loads(sale.items_json)
    
    receipt_data = {
        'sale_id': str(sale.sale_id),
        'timestamp': sale.timestamp.strftime('%Y-%m-%d %H:%M:%S'),
        'cashier': sale.cashier,
        'payment_method': sale.payment_method,
        'items': items,
        'subtotal': float(sale.subtotal),
        'tax': float(sale.tax),
        'discount': float(sale.discount),
        'total': float(sale.total)
    }
    
    return JsonResponse(receipt_data)
