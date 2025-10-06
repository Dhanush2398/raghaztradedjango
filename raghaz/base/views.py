from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.conf import settings
from .forms import RegisterForm, LoginForm, ProcessWithdrawalForm
from .models import User, Product, Purchase, Wallet, Commission, WithdrawalRequest, Payment
import shortuuid
import requests

auth_api = 'https://api-preprod.phonepe.com/apis/pg-sandbox'
pg_api = 'https://api-preprod.phonepe.com/apis/pg-sandbox'

clientId = "TESTVVUAT_2502041721357207510164"
clientVersion = "1"
clientSecret = "ZTcxNDQyZjUtZjQ3Mi00MjJmLTgzOWYtMWZmZWQ2ZjdkMzVi"
redirect_url = "http://127.0.0.1:8000"

def home(request):
    products = Product.objects.all()
    return render(request, 'index.html', {'products': products})


def about(request):
    return render(request, 'about.html')


def products(request):
    products = Product.objects.all()
    return render(request, 'product.html', {'products': products})


def contact(request):
    return render(request, 'contact.html')


def register(request):
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Account created successfully!")
            return redirect('login')
        messages.error(request, "Please correct the errors below.")
    else:
        form = RegisterForm()
    return render(request, 'register.html', {'form': form})


def login_view(request):
    if request.method == "POST":
        form = LoginForm(data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            return redirect('profile')
    else:
        form = LoginForm()
    return render(request, 'login.html', {'form': form})


def logout_view(request):
    logout(request)
    return redirect('login')


@login_required
def profile(request):
    wallet, _ = Wallet.objects.get_or_create(user=request.user)
    purchases = Purchase.objects.filter(buyer=request.user).order_by('-created_at')
    return render(request, "profile.html", {
        "user": request.user,
        "wallet": wallet,
        "purchases": purchases
    })


@login_required
def withdraw_wallet(request):
    wallet, _ = Wallet.objects.get_or_create(user=request.user)

    if wallet.balance <= 0:
        messages.error(request, "No balance available to withdraw.")
        return redirect('profile')

    if request.method == 'POST':
        WithdrawalRequest.objects.create(user=request.user, amount=wallet.balance)
        messages.success(request, "Withdrawal request submitted! Waiting for processing.")
        return redirect('profile')

    return render(request, 'withdraw_wallet.html', {'wallet': wallet})


@login_required
def process_withdrawal(request, withdrawal_id):
    withdrawal = get_object_or_404(WithdrawalRequest, id=withdrawal_id)

    if request.method == 'POST':
        form = ProcessWithdrawalForm(request.POST, instance=withdrawal)
        if form.is_valid():
            form.save()
            messages.success(request, "Withdrawal processed successfully.")
            return redirect('withdrawal_requests_list')
    else:
        form = ProcessWithdrawalForm(instance=withdrawal)

    return render(request, 'process_withdrawal.html', {'form': form, 'withdrawal': withdrawal})

@login_required
def pay(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    amount = product.discounted_price or product.price
    outputurl = f"https://sandbox.phonepe.com/pay?amount={amount}&product={product.id}"

    return render(request, 'pay.html', {
        'amount': amount,
        'outputurl': outputurl
    })

@login_required
def purchase_product(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    user = request.user
    amount = product.discounted_price or product.price

    # Generate unique order ID
    order_id = shortuuid.uuid()

    # Create a pending Payment object
    payment = Payment.objects.create(
        user=user,
        purchase=None,  # we will link it later after payment success
        order_id=order_id,
        amount=amount,
        status='initiated'
    )

    # === FIX: Use your actual variables here ===
    token_resp = requests.post(auth_api + "/v1/oauth/token", data={
        "client_id": clientId,
        "client_secret": clientSecret,
        "client_version": clientVersion,
        "grant_type": "client_credentials"
    }, headers={"Content-Type": "application/x-www-form-urlencoded"})

    access_token = token_resp.json().get('access_token')

    # === Prepare PhonePe Payment Request ===
    body = {
        "merchantOrderId": order_id,
        "amount": int(amount * 100),  # in paise
        "paymentFlow": {
            "type": "PG_CHECKOUT",
            "merchantUrls": {
                "redirectUrl": f"{redirect_url}/payment-return/{order_id}?product_id={product.id}"
            }
        }
    }

    response = requests.post(pg_api + "/checkout/v2/pay",
                             json=body,
                             headers={
                                 "Content-Type": "application/json",
                                 "Authorization": f"O-Bearer {access_token}"
                             })

    payurl = response.json().get('redirectUrl')

    if not payurl:
        messages.error(request, "Payment initialization failed. Try again.")
        return redirect('products')

    return render(request, "pay.html", {
        "outputurl": payurl,
        "amount": amount,
        "product_id": product.id
    })


@login_required
def payment_return(request, order_id):
    token_resp = requests.post(auth_api + "/v1/oauth/token", data={
        "client_id": clientId,
        "client_secret": clientSecret,
        "client_version": clientVersion,
        "grant_type": "client_credentials"
    }, headers={"Content-Type": "application/x-www-form-urlencoded"})

    access_token = token_resp.json().get('access_token')

    # === Check payment status ===
    response = requests.get(f"{pg_api}/checkout/v2/order/{order_id}/status",
                            headers={
                                "Content-Type": "application/json",
                                "Authorization": f"O-Bearer {access_token}"
                            })

    data = response.json()
    payment = get_object_or_404(Payment, order_id=order_id)

    if data.get("state") == "COMPLETED":
        payment.status = "success"
        payment.save()

        product_id = request.GET.get('product_id')
        product = get_object_or_404(Product, id=product_id)

        # Create purchase
        purchase = Purchase.objects.create(
            buyer=request.user,
            product=product,
            quantity=1,
            total_amount=product.discounted_price or product.price
        )

        payment.purchase = purchase
        payment.save()

        messages.success(request, "Payment successful! Product purchased.")
        return redirect('profile')
    else:
        payment.status = "failed"
        payment.save()
        messages.error(request, "Payment failed or pending. Try again.")
        return redirect('products')
