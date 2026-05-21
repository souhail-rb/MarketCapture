from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth import login
import re
from .utils import scrape_market_data
from .models import SearchLog, SavedProduct

def register(request):
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)  # Automatically log the user in after signing up
            return redirect('home')
    else:
        form = UserCreationForm()
    return render(request, 'analyzer/register.html', {'form': form})

# @login_required  <-- Remove or comment this out to make the home page public
def home(request):
    if not request.user.is_authenticated:
        return render(request, 'analyzer/landing.html')

    # Fetch recent logs to populate the history chart
    recent_logs = list(SearchLog.objects.filter(user=request.user).order_by('-timestamp')[:10])
    recent_logs.reverse() # Sort chronologically for the chart
    chart_labels = [log.timestamp.strftime("%b %d") for log in recent_logs]
    chart_values = [log.results_found for log in recent_logs]

    # Retrieve the last report and error from the session if they exist
    report = request.session.get('last_report')
    error = request.session.get('last_error')
    if request.method == "POST":
        print("POST request received!")
        url = request.POST.get('url')
        print(f"URL: {url}")
        report = scrape_market_data(url)
        if report:
            SearchLog.objects.create(user=request.user, url=url, results_found=len(report['all_products']))
            
            # Refetch data after new search to update chart instantly
            recent_logs = list(SearchLog.objects.filter(user=request.user).order_by('-timestamp')[:10])
            recent_logs.reverse()
            chart_labels = [log.timestamp.strftime("%b %d") for log in recent_logs]
            chart_values = [log.results_found for log in recent_logs]
            
            # Save the successful scan to the session
            request.session['last_report'] = report
            request.session['last_error'] = None
            error = None
        else:
            error = "We couldn't extract product data from this link or search query. The site may be blocking bots or the page structure is unrecognized."
            
            request.session['last_error'] = error
            request.session['last_report'] = None
            report = None
            
    return render(request, 'analyzer/index.html', {
        'report': report, 
        'error': error,
        'chart_labels': chart_labels,
        'chart_values': chart_values
    })

@login_required
def delete_product(request, product_id):
    if request.method == 'POST':
        product = get_object_or_404(SavedProduct, id=product_id, user=request.user)
        product.delete()
    return redirect('cart')

@login_required
def save_product(request):
    if request.method == 'POST':
        SavedProduct.objects.create(
            user=request.user,
            name=request.POST.get('name'),
            price=request.POST.get('price'),
            url=request.POST.get('url'),
            image=request.POST.get('image'),
            source=request.POST.get('source')
        )
        # If the request was sent in the background (AJAX), return a simple JSON success instead of a redirect
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({'status': 'success'})
    return redirect(request.META.get('HTTP_REFERER', 'home'))

@login_required
def cart_view(request):
    saved_products = SavedProduct.objects.filter(user=request.user).order_by('-saved_at')
    total_price = 0.0
    for sp in saved_products:
        if sp.price:
            num_str = re.sub(r'[^\d.]', '', str(sp.price))
            if num_str:
                parts = num_str.split('.')
                if len(parts) > 2:
                    num_str = parts[0] + '.' + ''.join(parts[1:])
                try:
                    total_price += float(num_str)
                except ValueError:
                    pass
                    
    return render(request, 'analyzer/cart.html', {'saved_products': saved_products, 'total_price': total_price})

@login_required
def history_view(request):
    logs = SearchLog.objects.filter(user=request.user).order_by('-timestamp')
    return render(request, 'analyzer/history.html', {'logs': logs})
