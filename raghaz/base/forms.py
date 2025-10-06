from django import forms
from django.contrib.auth import authenticate
from .models import User, Wallet
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone
from .models import WithdrawalRequest

class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=True)
    referrer_code = forms.CharField(required=False, label="Referral Code")

    class Meta:
        model = User
        fields = ['username', 'email', 'full_name', 'phone', 'password1', 'password2', 'referrer_code']

    def clean_referrer_code(self):
        code = self.cleaned_data.get('referrer_code')
        if code:
            try:
                referrer = User.objects.get(referral_code=code)
                if referrer.referral_count >= 2:
                    raise forms.ValidationError("This referral code has already been used by 2 users.")
            except User.DoesNotExist:
                raise forms.ValidationError("Invalid referral code.")
        return code

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']

        code = self.cleaned_data.get('referrer_code')
        if code:
            referrer = User.objects.get(referral_code=code)
            user.referrer = referrer

        if commit:
            user.save()
           
            Wallet.objects.create(user=user)

        return user
    
class LoginForm(forms.Form):
    username = forms.CharField(label='Username or Phone')
    password = forms.CharField(widget=forms.PasswordInput)

    def __init__(self, *args, **kwargs):
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        username_or_phone = self.cleaned_data.get('username', '').strip()
        password = self.cleaned_data.get('password', '').strip()

        if not username_or_phone or not password:
            raise forms.ValidationError("Both fields are required")

        user = authenticate(username=username_or_phone, password=password)

  
        if user is None:
            try:
                user_obj = User.objects.get(phone=username_or_phone)
                user = authenticate(username=user_obj.username, password=password)
            except User.DoesNotExist:
                pass

        if user is None:
            raise forms.ValidationError("Invalid username/phone or password")
        if not user.is_active:
            raise forms.ValidationError("This account is inactive")

        self.user_cache = user
        return self.cleaned_data

    def get_user(self):
        return self.user_cache
    


    
class ProcessWithdrawalForm(forms.ModelForm):
    class Meta:
        model = WithdrawalRequest
        fields = ['status']

    def save(self, commit=True):
        withdrawal = super().save(commit=False)
        if self.cleaned_data['status'] == 'completed' and withdrawal.status != 'completed':
            wallet = withdrawal.user.wallet
            wallet.balance -= withdrawal.amount
            wallet.save()
            withdrawal.processed_at = timezone.now()
        if commit:
            withdrawal.save()
        return withdrawal